"""v6 P0.1: baseline rows (reparse, first discovery, parser artifacts) stay out of the feed."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest

from apiripple.intel import inbox
from apiripple.store.db import Store
from tests.test_a6_intel import detail, seed


@pytest.fixture
def store(tmp_path: Path) -> Store:
    s = Store(tmp_path / "state.db")
    s.init_schema()
    return s


def _record(store: Store, run: int, key: str, origin: str, n: int = 1) -> list[int | None]:
    ids = []
    for i in range(n):
        msg = f"- {origin} status code {i} removed"
        d: dict[str, Any] = detail("breaking", msg, f"{origin}.{i}")
        d["origin"] = origin
        ids.append(store.record_change(run, key, "status", d, source_id="api", seq=i))
    return ids


def test_parser_upgrade_origin_rows_are_baseline_and_hidden(store: Store) -> None:
    run, key = seed(store)
    _record(store, run, key, "upstream", 1)
    _record(store, run, key, "parser_upgrade", 4)
    assert inbox.list_inbox(store)["total"] == 1
    with store.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM changes WHERE is_baseline = 1").fetchone()[0] == 4


def test_tool_origin_rows_are_baseline_and_hidden(store: Store) -> None:
    run, key = seed(store)
    _record(store, run, key, "upstream", 2)
    _record(store, run, key, "tool", 5)
    with store.connect() as conn:
        flagged = conn.execute("SELECT COUNT(*) FROM changes WHERE is_baseline = 1").fetchone()[0]
    assert flagged == 5

    feed = inbox.list_inbox(store)
    assert feed["total"] == 2
    assert all(i["detail"].get("origin") == "upstream" for i in feed["items"])
    assert sum(g["count"] for g in inbox.group_inbox(store)["groups"]) == 2
    assert store.list_changes()["total"] == 2
    assert store.summarize_changes()["total"] == 2


def test_history_view_can_opt_back_in(store: Store) -> None:
    run, key = seed(store)
    _record(store, run, key, "upstream", 1)
    _record(store, run, key, "tool", 3)
    assert inbox.list_inbox(store, include_baseline=True)["total"] == 4
    assert store.list_changes(include_baseline=True)["total"] == 4


def test_a_tool_row_never_sets_risk_in_digest_or_unread(store: Store) -> None:
    from apiripple.intel import watchlists as wl

    run, key = seed(store)
    _record(store, run, key, "tool", 4)
    created = wl.create_watchlist(store, name="all", rules={"sources": ["api"]})
    assert wl.unread_count(created["rules"], 0, store) == 0


def test_migration_flags_legacy_rows_and_is_reversible(tmp_path: Path) -> None:
    """Rehearsal in miniature: build the pre-010 shape, apply 010, check the counts, undo it."""
    s = Store(tmp_path / "legacy.db")
    s.init_schema()
    run, key = seed(s)
    with s.connect() as conn:
        conn.execute("UPDATE runs SET kind = 'reparse' WHERE id = ?", (run,))
        conn.execute(
            "INSERT INTO changes (run_id, page_key, change_type, detail_json, technical_risk, "
            "fingerprint, is_baseline) VALUES (?, ?, 'page', '{}', 'unknown', NULL, 0)",
            (run, key),
        )
        conn.execute(
            "INSERT INTO changes (run_id, page_key, change_type, detail_json, technical_risk, "
            "fingerprint, is_baseline) VALUES (?, ?, 'page', '{\"origin\": \"upstream\"}', "
            "'docs_only', 'fp-real', 0)",
            (run + 1, key),
        )
    sql = (
        Path(__file__).parents[1] / "source/apiripple/store/migrations/010_baseline.sql"
    ).read_text(encoding="utf-8")
    body = sql.split("ALTER TABLE changes ADD COLUMN is_baseline INTEGER NOT NULL DEFAULT 0;")[1]
    with sqlite3.connect(tmp_path / "legacy.db") as conn:
        conn.executescript(body.split("CREATE INDEX")[0])
        rows = dict(conn.execute("SELECT run_id, is_baseline FROM changes").fetchall())
        assert rows[run] == 1  # reparse run, unclassified legacy row
        assert rows[run + 1] == 0  # a real upstream row is never flagged
        conn.execute("UPDATE changes SET is_baseline = 0")
        assert conn.execute("SELECT SUM(is_baseline) FROM changes").fetchone()[0] == 0


def test_migration_011_flags_first_discovery_and_glued_status_pairs(tmp_path: Path) -> None:
    s = Store(tmp_path / "pairs.db")
    s.init_schema()
    run, key = seed(s)
    other = seed(s, name="GET /v1/other")[1]

    def row(conn: sqlite3.Connection, page: str, msg: str, ctype: str, risk: str) -> None:
        conn.execute(
            "INSERT INTO changes (run_id, page_key, change_type, detail_json, technical_risk, "
            "is_baseline) VALUES (?, ?, ?, json_object('message', ?), ?, 0)",
            (run, page, ctype, msg, risk),
        )

    with s.connect() as conn:
        row(conn, key, "- status code 201Created removed", "status", "potential_breaking")
        row(conn, key, "+ status code 201", "status", "non_breaking")
        row(conn, key, "- status code 404 removed", "status", "potential_breaking")  # real removal
        row(conn, other, "- status code 500Server removed", "status", "potential_breaking")  # lone
        row(conn, other, "New page discovered", "page", "unknown")
        row(conn, other, "New page discovered", "page", "non_breaking")  # classified: a real add
    sql = (
        Path(__file__).parents[1] / "source/apiripple/store/migrations/011_baseline_artifacts.sql"
    ).read_text(encoding="utf-8")
    with sqlite3.connect(tmp_path / "pairs.db") as conn:
        conn.executescript(sql)
        flagged = {
            r[0]: r[1]
            for r in conn.execute(
                "SELECT json_extract(detail_json, '$.message') || '|' || technical_risk, "
                "is_baseline FROM changes"
            )
        }
    assert flagged["- status code 201Created removed|potential_breaking"] == 1
    assert flagged["+ status code 201|non_breaking"] == 1
    assert flagged["- status code 404 removed|potential_breaking"] == 0
    assert flagged["- status code 500Server removed|potential_breaking"] == 0
    assert flagged["New page discovered|unknown"] == 1
    assert flagged["New page discovered|non_breaking"] == 0
