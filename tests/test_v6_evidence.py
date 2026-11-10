"""v6 P0.3: passage-level evidence."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from apiripple.intel import evidence, inbox
from apiripple.store.db import Store, utc_now_iso
from tests.test_a6_intel import detail, seed


@pytest.fixture
def store(tmp_path: Path) -> Store:
    s = Store(tmp_path / "ev.db")
    s.init_schema()
    return s


def _link_versions(
    store: Store, page_id: str, page_key: str, run_id: int, texts: tuple[str, str]
) -> tuple[int, int]:
    now = utc_now_iso()
    with store.connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO pages "
            "(page_key, page_id, source_id, display_name, first_seen, last_changed, content_hash) "
            "VALUES (?, ?, 'api', 'Page', ?, ?, 'h0')",
            (page_key, page_id, now, now),
        )
        ids: list[int] = []
        for idx, prose in enumerate(texts, start=1):
            h = f"hash{idx}"
            model = json.dumps({"prose_markdown": prose})
            conn.execute(
                "INSERT OR IGNORE INTO documents "
                "(content_hash, parser_version, model_json, normalized_hash, created_at) "
                "VALUES (?, '2.1.0', ?, ?, ?)",
                (h, model, h, now),
            )
            cur = conn.execute(
                "INSERT INTO page_versions "
                "(page_id, version_no, content_hash, normalized_hash, run_id, created_at, "
                "markdown, render_version) VALUES (?, ?, ?, ?, ?, ?, ?, '1')",
                (page_id, idx, h, h, run_id, now, prose),
            )
            ids.append(int(cur.lastrowid))
        conn.execute(
            "INSERT OR REPLACE INTO page_registry "
            "(page_id, page_key, source_id, current_version_id, status, note_path, kind, "
            "first_seen_run, last_seen_run, last_changed_run, updated_at) "
            "VALUES (?, ?, 'api', ?, 'active', 'APS/p.md', 'guide', ?, ?, ?, ?)",
            (page_id, page_key, ids[-1], run_id, run_id, run_id, now),
        )
    return ids[0], ids[1]


def test_evidence_shows_real_diff(store: Store) -> None:
    run, key = seed(store)
    page_id = "api:demo"
    before_id, after_id = _link_versions(
        store, page_id, key, run, ("Alpha only", "Beta changed")
    )
    d = {
        "message": "! prose section #root changed",
        "severity": "docs",
        "path": "#root",
        "event": "modified",
    }
    cid = store.record_change(run, key, "prose", d, source_id="api")
    assert cid
    with store.connect() as conn:
        conn.execute(
            "UPDATE changes SET before_version_id = ?, after_version_id = ? WHERE id = ?",
            (before_id, after_id, cid),
        )
    payload = evidence.build_evidence(store, cid)
    assert payload and payload["evidence_available"]
    assert "Alpha only" in payload["before_text"]
    assert "Beta" in payload["after_text"]
    assert payload["unified_diff"]


def test_prose_change_without_versions_stays_out_of_feed(store: Store) -> None:
    run, key = seed(store)
    d = detail("docs", "! prose section #root changed", "#root")
    d.pop("before", None)
    d.pop("after", None)
    store.record_change(run, key, "prose", d, source_id="api")
    assert inbox.list_inbox(store)["total"] == 0
    assert store.list_changes(include_baseline=False)["total"] == 1


def test_first_discovery_is_baseline_at_record_time(store: Store) -> None:
    run, key = seed(store)
    d = detail("additive", "New page discovered", "page", event="added")
    store.record_change(run, key, "page", d, source_id="api")
    assert inbox.list_inbox(store)["total"] == 0
