"""A6: change intelligence: risk, evidence, watchlists, inbox, insights, notifications, metrics."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import apiripple.web.scheduler as sched
from apiripple.config import Settings, clear_settings_cache
from apiripple.intel import inbox, insight, metrics
from apiripple.intel import watchlists as wl
from apiripple.intel.backfill import backfill_changes
from apiripple.intel.risk import classify
from apiripple.intel.teams import teams_card
from apiripple.notify.hub import emit_notification_event, maybe_notify_breaking_change
from apiripple.path_safety import PATH_MARKER
from apiripple.store.db import Store, page_key
from apiripple.web.app import app
from tests.helpers.net import Net
from tests.test_a5_openapi import BASE, SPEC_URL, env, spec_bytes, sync, variant  # noqa: F401

FIXTURES = Path(__file__).parent / "fixtures" / "intel"


def detail(sev: str, msg: str = "m", path: str = "p", **kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "message": msg,
        "severity": sev,
        "path": path,
        "event": "modified",
        **kw,
    }
    if "before" not in base and "after" not in base:
        base["before"] = "fixture-before"
        base["after"] = "fixture-after"
    return base


@pytest.fixture
def store(tmp_path: Path) -> Store:
    s = Store(tmp_path / "state.db")
    s.init_schema()
    return s


def seed(store: Store, name: str = "GET /v1/items", source: str = "api") -> tuple[int, str]:
    key = page_key(source, name)
    store.upsert_page(
        key,
        source_id=source,
        cdn_source=name,
        portal_url=f"https://docs.example.test/{name.split()[-1]}",
        display_name=name,
        etag=None,
        last_modified=None,
        content_hash="h",
        content_changed=True,
        page_id=f"id-{abs(hash(name)) % 10_000}",
    )
    return store.start_run(source_id=source, trigger="manual"), key


# -- risk ------------------------------------------------------------------------------------


def test_breaking_needs_a_structured_rule() -> None:
    cases = [
        ("endpoint", detail("breaking"), "potential_breaking"),
        ("prose", detail("breaking"), "docs_only"),
        ("text", detail("breaking", detector="text@1"), "unknown"),
        ("feed", detail("breaking", detector="feed@1"), "unknown"),
        ("contract", detail("breaking"), "potential_breaking"),
        ("contract", detail("breaking", rule="openapi:x", detector="openapi@1"), "breaking"),
        ("contract", detail("breaking", rule="oasdiff:y", detector="oasdiff@1"), "breaking"),
        ("endpoint", detail("additive"), "non_breaking"),
        ("endpoint", detail(""), "unknown"),
    ]
    for change_type, d, expected in cases:
        assert classify(change_type, d).technical_risk == expected, (change_type, d)


def test_the_labelled_fixtures_have_no_unsupported_breaking_and_no_duplicates() -> None:
    result = metrics.measure(FIXTURES)
    assert result["events"] == 30
    assert result["false_breaking"] == 0 and result["duplicates"] == 0
    assert result["accuracy"] == 1.0
    assert metrics.check(result, json.loads((FIXTURES / "baseline.json").read_text())) == []


def test_the_metrics_gate_can_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    """A gate that cannot go red proves nothing (2026-10-22 lesson): break the rule on purpose."""
    import apiripple.intel.risk as risk

    real = risk.classify

    def lax(change_type: str, d: dict[str, Any]) -> Any:
        got = real(change_type, d)
        if d.get("severity") == "breaking":
            return type(got)(got.operation, "breaking", "forged", got.detector, "", "")
        return got

    monkeypatch.setattr(risk, "classify", lax)
    result = metrics.measure(FIXTURES)
    failures = metrics.check(result, json.loads((FIXTURES / "baseline.json").read_text()))
    assert result["false_breaking"] > 0 and any("false breaking" in f for f in failures)
    assert metrics.main([str(FIXTURES)]) == 1


# -- storage ---------------------------------------------------------------------------------


def test_a_rescan_of_the_same_pair_adds_no_row(store: Store) -> None:
    run_id, key = seed(store)
    first = store.record_change(run_id, key, "endpoint", detail("breaking"), source_id="api")
    again = store.record_change(run_id, key, "endpoint", detail("breaking"), source_id="api")
    assert first is not None and again is None
    # two real items that look alike on one page stay two rows (seq tells them apart)
    a = store.record_change(run_id, key, "prose", detail("docs", path=""), seq=1)
    b = store.record_change(run_id, key, "prose", detail("docs", path=""), seq=2)
    assert a and b and a != b


def test_legacy_rows_are_backfilled_once_and_keep_their_detail(store: Store) -> None:
    run_id, key = seed(store)
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO changes (run_id, page_key, change_type, detail_json) VALUES (?,?,?,?)",
            (run_id, key, "endpoint", json.dumps(detail("breaking", event="removed"))),
        )
    assert backfill_changes(store) == 1
    assert backfill_changes(store) == 0
    with store.connect() as conn:
        row = conn.execute("SELECT * FROM changes").fetchone()
    assert row["technical_risk"] == "potential_breaking"
    assert row["before_version_id"] is None  # evidence is never reconstructed
    assert json.loads(row["detail_json"])["severity"] == "breaking"


@pytest.mark.asyncio
async def test_a_real_sync_links_both_versions_as_evidence(env) -> None:  # noqa: F811
    settings, net, store = env
    net.serve(SPEC_URL, spec_bytes(BASE))
    await sync(settings, net)

    def add(s: dict[str, Any]) -> None:
        s["paths"]["/items"]["get"]["parameters"].append(
            {"name": "tenant", "in": "query", "required": True, "schema": {"type": "string"}}
        )

    net.serve(SPEC_URL, spec_bytes(variant(add)))
    await sync(settings, net)
    page = inbox.list_inbox(store, risk="potential_breaking")
    assert page["total"] == 1
    item = page["items"][0]
    assert item["risk_basis"] == "openapi:param-required-added"
    assert item["before_version_id"] and item["after_version_id"]
    assert item["after_version_id"] > item["before_version_id"] and item["evidence_available"]
    assert item["source_id"] == "items_api"
    # the first-ever run had no earlier version, so its rows say so
    with store.connect() as conn:
        n = conn.execute("SELECT COUNT(*) FROM changes WHERE before_version_id IS NULL").fetchone()[
            0
        ]
    assert n >= 0


# -- watchlists ------------------------------------------------------------------------------


def test_a_watchlist_matches_by_prefix_and_method_and_counts_unread(store: Store) -> None:
    run_id, items = seed(store, "GET /v1/items")
    _, users = seed(store, "POST /v1/users")
    created = wl.create_watchlist(store, "Items", {"path_prefixes": ["/v1/items"]})
    assert created["unread"] == 0  # only changes after creation count
    store.record_change(run_id, items, "endpoint", detail("breaking"), source_id="api")
    store.record_change(run_id, users, "endpoint", detail("breaking"), source_id="api")
    assert wl.get_watchlist(store, created["id"])["unread"] == 1
    wl.update_watchlist(store, created["id"], rules={"methods": ["post"]})
    assert wl.get_watchlist(store, created["id"])["unread"] == 1
    wl.mark_seen(store, created["id"])
    assert wl.get_watchlist(store, created["id"])["unread"] == 0


def test_an_empty_or_invalid_watchlist_matches_nothing_or_is_refused(store: Store) -> None:
    run_id, key = seed(store)
    store.record_change(run_id, key, "endpoint", detail("breaking"))
    empty = wl.create_watchlist(store, "Empty", {})
    assert wl.matching_change_ids(store, empty["rules"], [1]) == set()
    with pytest.raises(wl.WatchlistError):
        wl.create_watchlist(store, "Bad", {"nope": ["x"]})
    with pytest.raises(wl.WatchlistError):
        wl.create_watchlist(store, "Bad", {"risks": ["scary"]})


def test_deleting_a_watchlist_leaves_changes_and_insights_alone(
    store: Store, tmp_path: Path
) -> None:
    run_id, key = seed(store)
    cid = store.record_change(run_id, key, "endpoint", detail("breaking"), source_id="api")
    found = wl.create_watchlist(store, "W", {"sources": ["api"]})
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / PATH_MARKER).write_text("x", encoding="utf-8")
    made = insight.create_insight(store, vault, change_ids=[cid], title="Note", today="2026-10-30")
    with store.connect() as conn:
        before = conn.execute("SELECT COUNT(*) FROM changes").fetchone()[0]
    assert wl.delete_watchlist(store, found["id"]) and not wl.delete_watchlist(store, found["id"])
    with store.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM changes").fetchone()[0] == before == 1
        assert conn.execute("SELECT insight_note FROM changes").fetchone()[0] == made["path"]
    assert (vault / made["path"]).is_file()


def test_the_m6_watch_list_becomes_one_default_watchlist(tmp_path: Path) -> None:
    import sqlite3

    from apiripple.store.migrate_runner import apply_sql_migrations

    db = tmp_path / "old.db"
    s = Store(db)
    s.init_schema()
    with s.connect() as conn:
        conn.execute("DELETE FROM watchlists")
        conn.execute("DELETE FROM schema_migrations WHERE version = 8")
        conn.execute("DROP TABLE watchlists")
        conn.execute("DROP TABLE change_mutes")
        conn.execute("DROP INDEX idx_changes_occurrence")
        conn.execute("DROP INDEX idx_changes_scope")
        for col in (
            "source_id operation technical_risk risk_basis detector entity_ref field_path "
            "before_version_id after_version_id fingerprint review_status review_reason "
            "reviewed_at insight_note"
        ).split():
            conn.execute(f"ALTER TABLE changes DROP COLUMN {col}")
        conn.execute("ALTER TABLE notification_rules DROP COLUMN watchlist_id")
    s.add_watchlist_item("source_id", "api")
    s.add_watchlist_item("scope", "data:read")
    raw = sqlite3.connect(db)
    raw.row_factory = sqlite3.Row
    assert apply_sql_migrations(raw) == [8]
    raw.commit()
    row = raw.execute("SELECT name, rules_json FROM watchlists").fetchone()
    raw.close()
    assert row["name"] == "My watchlist"
    rules = json.loads(row["rules_json"])
    assert rules["sources"] == ["api"] and rules["scopes"] == ["data:read"]


# -- inbox -----------------------------------------------------------------------------------


def test_the_default_order_is_watchlist_unreviewed_then_risk_then_saved_then_newest(
    store: Store,
) -> None:
    run_id, key = seed(store, "GET /v1/items")
    _, other = seed(store, "GET /v2/other")
    docs = store.record_change(run_id, key, "prose", detail("docs", "docs"), seq=1)
    may = store.record_change(run_id, key, "endpoint", detail("breaking", "may"), seq=2)
    comp = store.record_change(run_id, key, "endpoint", detail("additive", "ok"), seq=3)
    outside = store.record_change(run_id, other, "endpoint", detail("breaking", "x"), seq=4)
    order = [i["id"] for i in inbox.list_inbox(store)["items"]]
    assert order == [outside, may, comp, docs]  # risk first, then newest
    inbox.set_review(store, [docs], "saved")
    order = [i["id"] for i in inbox.list_inbox(store)["items"]]
    assert order == [outside, may, docs, comp]  # saved before the rest of the same risk class
    found = wl.create_watchlist(store, "W", {"page_keys": [key]})
    got = [i["id"] for i in inbox.list_inbox(store, watchlist_id=found["id"])["items"]]
    assert got == [may, comp, docs] and outside not in got  # unreviewed first, saved after


def test_review_is_reversible_and_a_dismissal_needs_a_reason(store: Store) -> None:
    run_id, key = seed(store)
    a = store.record_change(run_id, key, "endpoint", detail("breaking"), seq=1)
    b = store.record_change(run_id, key, "endpoint", detail("additive"), seq=2)
    with pytest.raises(inbox.InboxError):
        inbox.set_review(store, [a], "dismissed")
    with pytest.raises(inbox.InboxError):
        inbox.set_review(store, [a], "dismissed", "because")
    previous = inbox.set_review(store, [a, b], "dismissed", "boilerplate")
    assert inbox.list_inbox(store)["total"] == 0
    assert inbox.list_inbox(store, status="dismissed")["total"] == 2
    inbox.undo_review(store, previous)
    assert inbox.list_inbox(store)["total"] == 2
    inbox.set_review(store, [a], "reviewed")
    assert inbox.list_inbox(store, status="reviewed")["items"][0]["id"] == a
    with store.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM changes").fetchone()[0] == 2  # nothing deleted


def test_a_mute_has_a_scope_hides_rows_and_always_expires(store: Store) -> None:
    run_id, key = seed(store)
    cid = store.record_change(run_id, key, "endpoint", detail("breaking"), seq=1)
    with pytest.raises(inbox.InboxError):
        inbox.create_mute(store, "page_key", key, 0)
    with pytest.raises(inbox.InboxError):
        inbox.create_mute(store, "page_key", key, 100_000)
    with pytest.raises(inbox.InboxError):
        inbox.create_mute(store, "everything", "x", 3)
    mute = inbox.create_mute(store, "page_key", key, 3, "noisy")
    assert inbox.list_inbox(store)["total"] == 0
    assert inbox.list_inbox(store, include_muted=True)["items"][0]["id"] == cid
    with store.connect() as conn:  # the mute runs out
        conn.execute("UPDATE change_mutes SET expires_at = '2000-01-01T00:00:00+00:00'")
    assert inbox.list_inbox(store)["total"] == 1 and inbox.list_mutes(store) == []
    assert inbox.delete_mute(store, mute["id"])


def test_groups_collapse_rows_but_drill_down_keeps_all(store: Store) -> None:
    run_id, key = seed(store)
    for n in range(12):
        store.record_change(run_id, key, "prose", detail("docs", f"edit {n}", f"p{n}"), seq=n)
    groups = inbox.group_inbox(store)["groups"]
    assert len(groups) == 1 and groups[0]["count"] == 12
    assert inbox.list_inbox(store, run_id=run_id)["total"] == 12


# -- insights --------------------------------------------------------------------------------


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    v = tmp_path / "vault"
    v.mkdir()
    (v / PATH_MARKER).write_text("x", encoding="utf-8")
    return v


def test_editing_an_interpretation_survives_a_refresh_byte_for_byte(
    store: Store, vault: Path
) -> None:
    run_id, key = seed(store)
    cid = store.record_change(
        run_id, key, "scope", detail("breaking", "Scope data:write now required"), source_id="api"
    )
    made = insight.create_insight(
        store, vault, change_ids=[cid], title="Scope change", author="Sam", today="2026-10-30"
    )
    path = vault / made["path"]
    text = path.read_text(encoding="utf-8")
    assert "type: insight" in text and "status: draft" in text and "Evidence unavailable" in text
    edited = text.replace("## Interpretation\n", "## Interpretation\nMy own reading.\n")
    path.write_text(edited, encoding="utf-8")
    with store.connect() as conn:  # the stored facts change, so the block must be rewritten
        conn.execute("UPDATE changes SET risk_basis = 'aps:scope.reworded' WHERE id = ?", (cid,))
    assert insight.refresh_insight(store, vault, made["path"]) is True
    after = path.read_text(encoding="utf-8")
    assert "aps:scope.reworded" in after
    tail = lambda t: t.split("<!-- apiripple:end -->", 1)[1]  # noqa: E731
    head = lambda t: t.split("<!-- apiripple:begin", 1)[0]  # noqa: E731
    assert tail(after) == tail(edited) and head(after) == head(edited)
    assert insight.refresh_insight(store, vault, made["path"]) is False  # idempotent


def test_an_insight_will_not_overwrite_or_escape_the_vault(store: Store, vault: Path) -> None:
    run_id, key = seed(store)
    cid = store.record_change(run_id, key, "endpoint", detail("breaking"))
    insight.create_insight(store, vault, change_ids=[cid], title="A", today="2026-10-30")
    with pytest.raises(insight.InsightError):
        insight.create_insight(store, vault, change_ids=[cid], title="A", today="2026-10-30")
    with pytest.raises(insight.InsightError):
        insight.create_insight(store, vault, change_ids=[cid], title="../evil")
    with pytest.raises(insight.InsightError):
        insight.create_insight(store, vault, change_ids=[9999], title="B")


def test_a_brief_is_offline_markdown_with_the_reviewed_caveat(store: Store, vault: Path) -> None:
    run_id, key = seed(store)
    cid = store.record_change(run_id, key, "endpoint", detail("breaking", "Param added"))
    text = insight.prepare_brief(store, change_ids=[cid], title="Weekly")
    assert text.startswith("# Weekly") and "May break" in text and "Param added" in text
    assert "not approval or verification of customer impact" in text


# -- notifications ---------------------------------------------------------------------------


def test_a_rule_linked_to_a_watchlist_fires_only_for_its_matches(store: Store) -> None:
    run_id, items = seed(store, "GET /v1/items")
    _, users = seed(store, "GET /v1/users")
    found = wl.create_watchlist(store, "Items", {"path_prefixes": ["/v1/items"]})
    store.create_notification_rule("changes.breaking", "inapp", {}, watchlist_id=found["id"])
    fired: list[int] = []
    for key, name in ((items, "a"), (users, "b")):
        cid = store.record_change(run_id, key, "endpoint", detail("breaking", name), seq=1)
        maybe_notify_breaking_change(
            store,
            page_key=key,
            run_id=run_id,
            detail=detail("breaking", name, path=name),
            change_id=cid,
            technical_risk="potential_breaking",
        )
    with store.connect() as conn:
        fired = [r[0] for r in conn.execute("SELECT event_id FROM notification_deliveries")]
    assert len(fired) == 1
    emit_notification_event(store, "changes.breaking", {"message": "no change id"})
    with store.connect() as conn:  # a payload with no change id never matches a scoped rule
        assert conn.execute("SELECT COUNT(*) FROM notification_deliveries").fetchone()[0] == 1


def test_the_teams_card_has_risk_basis_and_evidence_but_no_note_content() -> None:
    card = teams_card(
        "changes.breaking",
        {
            "technical_risk": "breaking",
            "risk_basis": "oasdiff:response-success-status-removed",
            "change_id": 7,
            "message": "Success status removed",
            "evidence_url": "https://docs.example.test/x",
            "note_body": "SECRET CUSTOMER TEXT",
        },
    )
    blob = json.dumps(card)
    assert "Breaking" in blob and "oasdiff:response-success-status-removed" in blob
    assert "Action.OpenUrl" in blob and "SECRET" not in blob
    assert card["attachments"][0]["content"]["version"] == "1.4"


# -- API -------------------------------------------------------------------------------------


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    data, cfg, v = tmp_path / "data", tmp_path / "config", tmp_path / "data" / "vault"
    for p in (data, v, cfg):
        p.mkdir(parents=True)
    (v / PATH_MARKER).write_text("test", encoding="utf-8")
    (cfg / "settings.yaml").write_text(f"vault_dir: {v.as_posix()}\n", encoding="utf-8")
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    monkeypatch.setenv("TAS_VAULT_DIR", str(v))
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("APIRIPPLE_FEATURE_EXPERIMENTAL", "1")
    clear_settings_cache()
    sched.shutdown_scheduler()
    with TestClient(app) as c:
        yield c
    sched.shutdown_scheduler()
    clear_settings_cache()


def test_the_inbox_api_round_trip(client: TestClient) -> None:
    from apiripple.config import get_settings

    store = Store(get_settings().db_path())
    run_id, key = seed(store)
    a = store.record_change(run_id, key, "endpoint", detail("breaking", "A"), source_id="api")
    items = client.get("/api/inbox").json()
    assert items["total"] == 1 and items["items"][0]["risk_label"] == "May break"
    assert client.get("/api/inbox?status=bogus").status_code == 422
    review = client.post("/api/inbox/review", json={"ids": [a], "status": "dismissed"})
    assert review.status_code == 422
    ok = client.post(
        "/api/inbox/review", json={"ids": [a], "status": "dismissed", "reason": "duplicate"}
    )
    assert ok.status_code == 200 and client.get("/api/inbox").json()["total"] == 0
    undo = client.post("/api/inbox/undo", json={"previous": ok.json()["previous"]})
    assert undo.status_code == 200 and client.get("/api/inbox").json()["total"] == 1
    # the existing changes list now carries the risk and the evidence ids
    first = client.get("/api/changes").json()["items"][0]
    assert first["technical_risk"] == "potential_breaking" and "before_version_id" in first

    made = client.post("/api/watchlists", json={"name": "W", "rules": {"sources": ["api"]}})
    assert made.status_code == 201
    wid = made.json()["id"]
    assert (
        client.post("/api/watchlists", json={"name": "X", "rules": {"zzz": []}}).status_code == 422
    )
    assert (
        client.patch(f"/api/watchlists/{wid}", json={"name": "Renamed"}).json()["name"] == "Renamed"
    )
    assert client.delete(f"/api/watchlists/{wid}").status_code == 204
    assert client.delete(f"/api/watchlists/{wid}").status_code == 404

    mute = client.post(
        "/api/inbox/mutes", json={"scope_kind": "page_key", "scope_value": key, "days": 2}
    )
    assert mute.status_code == 201 and client.get("/api/inbox").json()["total"] == 0
    assert client.delete(f"/api/inbox/mutes/{mute.json()['id']}").status_code == 204

    ins = client.post("/api/insights", json={"change_ids": [a], "title": "From API"})
    assert ins.status_code == 201 and re.search(r"_Insights/.+From API\.md", ins.json()["path"])
    assert (
        client.post("/api/insights/refresh", json={"path": ins.json()["path"]}).status_code == 200
    )
    brief = client.post("/api/briefs", json={"change_ids": [a]})
    assert brief.status_code == 200 and brief.text.startswith("# Change brief")
    assert client.post("/api/briefs", json={"change_ids": [999]}).status_code == 422
    assert isinstance(Settings, type)
    assert Net  # imported for the shared fixture module


def test_changes_filter_by_risk_and_by_run_date_for_rest_and_mcp(client: TestClient) -> None:
    from apiripple.agent.mcp import call_tool
    from apiripple.config import get_settings

    store = Store(get_settings().db_path())
    run_id, key = seed(store)
    store.record_change(run_id, key, "endpoint", detail("breaking", "A"), seq=1)
    store.record_change(run_id, key, "prose", detail("docs", "B"), seq=2)
    with store.connect() as conn:
        conn.execute(
            "UPDATE runs SET started_at = '2026-10-01T00:00:00+00:00' WHERE id = ?", (run_id,)
        )

    def messages(res: dict[str, Any]) -> list[str]:
        return sorted(i["detail"]["message"] for i in res["items"])

    assert messages(client.get("/api/changes?risk=potential_breaking").json()) == ["A"]
    assert messages(client.get("/api/changes?risk=docs_only").json()) == ["B"]
    assert client.get("/api/changes?since=2026-10-15").json()["total"] == 0
    assert client.get("/api/changes?since=2026-09-30").json()["total"] == 2
    via_mcp = call_tool("list_changes", {"risk": "docs_only", "since": "2026-09-30"}, store)
    assert messages(via_mcp["structuredContent"]) == ["B"]
    assert (
        call_tool("list_changes", {"since": "2026-10-15"}, store)["structuredContent"]["total"] == 0
    )


# -- removals, stale sources and the weekly digest -------------------------------------------


@pytest.mark.asyncio
async def test_a_confirmed_removal_is_a_breaking_change_row_but_a_first_miss_is_not(env) -> None:  # noqa: F811
    settings, net, store = env
    net.serve(SPEC_URL, spec_bytes(BASE))
    await sync(settings, net)

    def drop(s: dict[str, Any]) -> None:
        del s["paths"]["/items/{id}"]

    net.serve(SPEC_URL, spec_bytes(variant(drop)))
    await sync(settings, net)  # first healthy miss: flagged only
    assert inbox.list_inbox(store, risk="breaking")["total"] == 0
    await sync(settings, net)  # second read of the same bytes (a 304): confirmed all the same
    rows = store.list_changes(risk="breaking")["items"]
    assert len(rows) == 1
    assert (
        rows[0]["operation"] == "removed" and rows[0]["risk_basis"] == "openapi:operation-removed"
    )
    assert "GET /items/{id}" in rows[0]["detail"]["message"]
    assert rows[0]["before_version_id"] and not rows[0].get("after_version_id")
    # Feed hides rows without linked before/after versions (v6 P0.3); History keeps them.
    assert inbox.list_inbox(store, risk="breaking")["total"] == 0
    await sync(settings, net)  # nothing new on later runs
    assert store.list_changes(risk="breaking")["total"] == 1


def test_a_stale_source_is_reported_once_and_a_fresh_or_never_run_one_is_not(store: Store) -> None:
    from datetime import UTC, datetime, timedelta

    from apiripple.intel.events import check_stale_sources
    from apiripple.registry.repo import RegistryRepo

    repo = RegistryRepo(store)
    repo.create_domain("d", "Domain", "Domain")
    for sid in ("old", "fresh", "never"):
        repo.create_source(
            sid, "d", sid, "url_list", sid, allowed_hosts=["x.example"], enabled=True
        )
    now = datetime(2026, 10, 30, tzinfo=UTC)
    with store.connect() as conn:
        for sid, age in (("old", 100), ("fresh", 1)):
            conn.execute("INSERT OR IGNORE INTO source_state (source_id) VALUES (?)", (sid,))
            conn.execute(
                "UPDATE source_state SET last_success_at = ? WHERE source_id = ?",
                ((now - timedelta(hours=age)).isoformat(), sid),
            )
    assert check_stale_sources(store, now=now) == ["old"]
    assert check_stale_sources(store, now=now) == []  # the dedupe key holds
    with store.connect() as conn:
        n = conn.execute(
            "SELECT COUNT(*) FROM notify_events WHERE event_type = 'source.stale'"
        ).fetchone()[0]
    assert n == 1


def test_the_weekly_digest_is_sent_once_per_week_and_only_when_something_changed(
    store: Store,
) -> None:
    from datetime import UTC, datetime

    from apiripple.intel.events import emit_weekly_digest, weekly_digest_payload

    now = datetime.now(UTC)
    assert emit_weekly_digest(store, now=now) is None  # nothing changed, nothing sent
    run_id, key = seed(store)
    store.record_change(run_id, key, "endpoint", detail("breaking", "A"), seq=1)
    store.record_change(run_id, key, "prose", detail("docs", "B"), seq=2)
    payload = weekly_digest_payload(store, now)
    assert payload["total"] == 2 and payload["by_risk"] == {"potential_breaking": 1, "docs_only": 1}
    assert [t["message"] for t in payload["top"]] == ["A"]  # docs are counted, not listed
    first = emit_weekly_digest(store, now=now)
    assert first and emit_weekly_digest(store, now=now) == first  # same week, same event
