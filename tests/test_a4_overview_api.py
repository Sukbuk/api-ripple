"""A4: domain and source overview payloads."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

import apiripple.web.scheduler as sched
from apiripple.config import clear_settings_cache, get_settings
from apiripple.path_safety import PATH_MARKER
from apiripple.store.db import Store
from apiripple.web.app import app


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    data, cfg = tmp_path / "data", tmp_path / "config"
    vault = data / "vault"
    for p in (data, vault, cfg):
        p.mkdir(parents=True)
    (vault / PATH_MARKER).write_text("test", encoding="utf-8")
    (cfg / "settings.yaml").write_text(f"vault_dir: {vault.as_posix()}\n", encoding="utf-8")
    (cfg / "sources.yaml").write_text(
        yaml.safe_dump(
            {
                "toc_base_url": "https://toc.example.com",
                "page_base_url": "https://pages.example.com",
                "portal_base_url": "https://portal.example.com/en/docs",
                "sources": [
                    {"id": "a_v1", "title": "Alpha", "enabled": True},
                    {"id": "b_v1", "title": "Beta", "enabled": True},
                    {"id": "c_v1", "title": "Gamma", "enabled": False},
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    monkeypatch.setenv("TAS_VAULT_DIR", str(vault))
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    clear_settings_cache()
    sched.shutdown_scheduler()
    with TestClient(app) as c:
        yield c
    sched.shutdown_scheduler()
    clear_settings_cache()


def _run(store: Store, source_id: str, status: str, failed: int = 0) -> int:
    run_id = store.start_run(source_id=source_id, trigger="manual")
    store.finish_run(
        run_id,
        status=status,
        pages_total=4,
        pages_ok=4 - failed,
        pages_not_modified=0,
        pages_failed=failed,
        summary={"published": status != "failed", "gate": "", "errors": ["boom"] * failed},
    )
    return run_id


def test_domain_overview_has_one_row_per_source_with_a_health_word(client: TestClient) -> None:
    store = Store(get_settings().db_path())
    _run(store, "a_v1", "success")
    _run(store, "b_v1", "failed")
    body = client.get("/api/registry/domains/aps/overview").json()
    health = {s["id"]: s["health"] for s in body["sources"]}
    assert health == {"a_v1": "healthy", "b_v1": "failing", "c_v1": "disabled"}
    assert body["kpis"]["sources"] == 3 and body["kpis"]["enabled"] == 2
    assert body["kpis"]["healthy"] == 1 and body["needs_attention"] == ["b_v1"]
    assert client.get("/api/registry/domains/nope/overview").status_code == 404


def test_a_source_that_never_ran_says_so_and_a_partial_run_warns(client: TestClient) -> None:
    store = Store(get_settings().db_path())
    _run(store, "b_v1", "partial", failed=1)
    rows = {s["id"]: s for s in client.get("/api/registry/domains/aps/overview").json()["sources"]}
    assert rows["a_v1"]["health"] == "never_run" and rows["a_v1"]["last_run_at"] is None
    assert rows["b_v1"]["health"] == "warning"


def test_source_overview_carries_schedule_origin_policy_and_runs(client: TestClient) -> None:
    store = Store(get_settings().db_path())
    _run(store, "a_v1", "success")
    client.put(
        "/api/schedule",
        json={"mode": "interval", "interval_minutes": 120, "cron": "0 3 * * 1", "enabled": True},
    )
    body = client.get("/api/registry/sources/a_v1/overview").json()
    assert body["domain_name"] == "Autodesk Platform Services"
    assert body["summary"]["schedule_origin"] == "global" and body["summary"]["next_run_time"]
    assert body["runs"][0]["status"] == "success" and body["runs"][0]["published"] is True
    policy = {p["key"]: p for p in body["policy"]}
    assert policy["success_threshold"]["origin"] == "global"
    assert [t["role"] for t in body["targets"]] == ["toc"]


def test_source_runs_endpoint_is_newest_first_and_scoped(client: TestClient) -> None:
    store = Store(get_settings().db_path())
    first = _run(store, "a_v1", "success")
    _run(store, "b_v1", "success")
    second = _run(store, "a_v1", "partial", failed=2)
    runs = client.get("/api/registry/sources/a_v1/runs").json()
    assert [r["id"] for r in runs] == [second, first]
    assert runs[0]["errors"] == ["boom", "boom"]
    assert client.get("/api/registry/sources/nope/runs").status_code == 404
