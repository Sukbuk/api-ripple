"""v6 PR3: tiers, customers, inbox filters."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apiripple.intel import customers as cust
from apiripple.intel import inbox
from apiripple.intel.tiers import tier_for_change
from apiripple.store.db import Store
from apiripple.web.app import app
from tests.test_a6_intel import detail, seed


@pytest.fixture
def store(tmp_path: Path) -> Store:
    s = Store(tmp_path / "state.db")
    s.init_schema()
    return s


def test_tier_for_change_priorities(store: Store) -> None:
    run, key = seed(store)
    rules = {"sources": ["api"]}
    manifest = {"page_keys": [key]}
    breaking = {
        "source_id": "api",
        "page_key": key,
        "technical_risk": "potential_breaking",
        "detail": detail("breaking", "status removed"),
    }
    assert tier_for_change(breaking, rules, manifest) == "needs_review"
    additive = {
        **breaking,
        "technical_risk": "non_breaking",
        "detail": detail("additive", "field added"),
    }
    assert tier_for_change(additive, rules, manifest) == "worth_a_look"
    docs = {
        **breaking,
        "technical_risk": "docs_only",
        "detail": detail("docs", "typo fixed"),
    }
    assert tier_for_change(docs, None, None) == "background"
    deadline = {
        **breaking,
        "technical_risk": "docs_only",
        "detail": {"message": "Deprecated; removed on 2026-12-01"},
    }
    assert tier_for_change(deadline, None, None) == "needs_review"


def test_inbox_tier_filter_and_since_last_visit(store: Store) -> None:
    run, key = seed(store)
    store.record_change(
        run,
        key,
        "status",
        detail("breaking", "status removed"),
        source_id="api",
    )
    store.record_change(
        run,
        key,
        "status",
        detail("additive", "optional field"),
        source_id="api",
        seq=1,
    )
    stamp = datetime.now(UTC).replace(microsecond=0).isoformat()
    store.set_app_state(inbox.LAST_INBOX_VISIT_KEY, stamp)
    with store.connect() as conn:
        conn.execute(
            "UPDATE runs SET started_at = ? WHERE id = ?",
            ("2000-01-01T00:00:00+00:00", run),
        )
    old_only = inbox.list_inbox(store, since_last_visit=True)
    assert old_only["since_last_visit"] is True
    assert old_only["total"] == 0
    with store.connect() as conn:
        conn.execute(
            "UPDATE runs SET started_at = ? WHERE id = ?",
            ("2099-01-01T00:00:00+00:00", run),
        )
    needs = inbox.list_inbox(store, tier="needs_review")
    assert needs["total"] >= 1
    assert all(i["tier"] == "needs_review" for i in needs["items"])


def test_customer_crud_and_postman_import(store: Store) -> None:
    run, key = seed(store)
    page_id = "pg-100"
    with store.connect() as conn:
        conn.execute("UPDATE pages SET page_id = ? WHERE page_key = ?", (page_id, key))
    now = datetime.now(UTC).replace(microsecond=0).isoformat()
    with store.connect() as conn:
        cur = conn.execute(
            "INSERT INTO postman_collections "
            "(name, description, settings_json, created_at, updated_at) "
            "VALUES ('demo', '', '{}', ?, ?)",
            (now, now),
        )
        col_id = int(cur.lastrowid)
        conn.execute(
            "INSERT INTO postman_collection_items "
            "(collection_id, page_id, position) VALUES (?, ?, 0)",
            (col_id, page_id),
        )
    created = cust.create_customer(store, "Acme", source_ids=["api"])
    updated = cust.import_manifest_from_postman(store, created["id"], col_id)
    assert page_id in updated["manifest"]["page_ids"]
    assert "api" in updated["source_ids"]


def test_customers_api_requires_experimental_flag(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    from apiripple.config import Settings, clear_settings_cache

    monkeypatch.setenv("TAS_DATA_DIR", str(store.db_path.parent))
    monkeypatch.delenv("APIRIPPLE_FEATURE_EXPERIMENTAL", raising=False)
    clear_settings_cache()
    Settings(_env_file=None)
    client = TestClient(app)
    assert client.get("/api/customers").status_code == 403


def test_customers_api(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    from apiripple.config import Settings, clear_settings_cache

    monkeypatch.setenv("TAS_DATA_DIR", str(store.db_path.parent))
    monkeypatch.setenv("APIRIPPLE_FEATURE_EXPERIMENTAL", "1")
    clear_settings_cache()
    Settings(_env_file=None)
    client = TestClient(app)
    resp = client.post("/api/customers", json={"name": "Beta Corp", "source_ids": ["api"]})
    assert resp.status_code == 201
    cid = resp.json()["id"]
    assert client.get(f"/api/customers/{cid}").json()["name"] == "Beta Corp"
    assert client.delete(f"/api/customers/{cid}").status_code == 204
