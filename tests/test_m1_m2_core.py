from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apiripple.discovery.toc import DiscoveredPage
from apiripple.health.sync_health import compute_sync_health
from apiripple.identity.page_id import assign_page_ids
from apiripple.store.db import Store, utc_now_iso
from apiripple.sync_lock import LEASE_SECONDS, release_sync_lock, try_acquire_sync_lock
from apiripple.web.app import app


def _page(source: str, cdn: str) -> DiscoveredPage:
    return DiscoveredPage(
        source_id=source,
        api_name="api",
        api_title="API",
        doc_version="v1",
        display_name="D",
        url_path=cdn,
        cdn_source=cdn,
        portal_url="https://example.com",
        breadcrumb=[],
        url_path_chain=[cdn],
    )


def test_assign_page_ids_order_independent() -> None:
    pages_a = [_page("s", "b"), _page("s", "a")]
    pages_b = list(reversed(pages_a))
    assert assign_page_ids(pages_a) == assign_page_ids(pages_b)


def test_sync_lock_lease_expires_without_heartbeat(tmp_path: Path) -> None:
    store = Store(tmp_path / "state.db")
    store.init_schema()
    assert try_acquire_sync_lock(store, 1000)[0]
    stale = store.get_app_state("sync_lock")
    assert isinstance(stale, dict)
    old = (datetime.now(timezone.utc) - timedelta(seconds=LEASE_SECONDS + 5)).isoformat()
    stale["heartbeat_at"] = old
    stale["acquired_at"] = old
    store.set_app_state("sync_lock", stale)
    ok, _msg = try_acquire_sync_lock(store, 2000)
    assert ok
    release_sync_lock(store, 2000)


def test_sync_health_degraded_on_failed_run(tmp_path: Path) -> None:
    store = Store(tmp_path / "state.db")
    store.init_schema()
    run_id = store.start_run(kind="sync")
    store.finish_run(
        run_id,
        status="failed",
        pages_total=10,
        pages_ok=0,
        pages_not_modified=0,
        pages_failed=10,
        summary={},
    )
    health = compute_sync_health(store, active_job=None)
    assert health["state"] == "degraded"


def test_healthz_endpoints(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import yaml

    data = tmp_path / "data"
    cfg = tmp_path / "config"
    data.mkdir()
    cfg.mkdir()
    (cfg / "sources.yaml").write_text(
        yaml.safe_dump(
            {
                "toc_base_url": "https://example.com",
                "page_base_url": "https://example.com",
                "portal_base_url": "https://example.com",
                "sources": [],
            }
        ),
        encoding="utf-8",
    )
    db = data / "state.db"
    Store(db).init_schema()
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    monkeypatch.setenv("TAS_TEST_ALLOW_HOSTS", "testserver")
    monkeypatch.setenv("TAS_DISABLE_API_AUTH", "1")
    from apiripple.config import clear_settings_cache

    clear_settings_cache()
    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200
        assert client.get("/readyz").status_code == 200
        assert client.get("/api/healthz").status_code == 200
