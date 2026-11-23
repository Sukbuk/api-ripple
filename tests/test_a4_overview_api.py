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


def _document(
    store: Store, source_id: str, slug: str, name: str, kind: str, status: str = "active"
) -> None:
    now = "2026-10-29T00:00:00+00:00"
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO pages (page_key, source_id, cdn_source, portal_url, display_name, "
            "first_seen, last_changed) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (f"k-{slug}", source_id, slug, f"https://x/{slug}", name, now, now),
        )
        conn.execute(
            "INSERT INTO page_registry (page_id, page_key, source_id, note_path, kind, status, "
            "updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                f"{source_id}:{slug}",
                f"k-{slug}",
                source_id,
                f"APS/Alpha/{name}.md",
                kind,
                status,
                now,
            ),
        )


def test_documents_tab_filters_by_kind_and_text_and_hides_removed(client: TestClient) -> None:
    store = Store(get_settings().db_path())
    _document(store, "a_v1", "one", "Create asset", "http_reference")
    _document(store, "a_v1", "two", "Getting started", "guide")
    _document(store, "a_v1", "gone", "Old page", "guide", status="removed")
    _document(store, "b_v1", "other", "Other source", "guide")
    body = client.get("/api/registry/sources/a_v1/documents").json()
    assert body["total"] == 2 and body["kinds"] == ["guide", "http_reference"]
    assert [i["display_name"] for i in body["items"]] == ["Create asset", "Getting started"]
    guides = client.get("/api/registry/sources/a_v1/documents?kind=guide").json()
    assert [i["display_name"] for i in guides["items"]] == ["Getting started"]
    found = client.get("/api/registry/sources/a_v1/documents?q=100%25").json()
    assert found["total"] == 0  # a literal percent sign, not a wildcard
    assert client.get("/api/registry/sources/a_v1/documents?q=asset").json()["total"] == 1
    assert client.get("/api/registry/sources/nope/documents").status_code == 404


def test_global_overview_first_run_then_needs_attention(client: TestClient) -> None:
    first = client.get("/api/registry/overview").json()
    assert first["first_run"] is False  # two sources are enabled, so the app is not empty
    assert first["sync_health"]["state"] in ("never_synced", "healthy", "degraded", "running")
    store = Store(get_settings().db_path())
    _run(store, "a_v1", "failed")
    _run(store, "b_v1", "success")
    body = client.get("/api/registry/overview").json()
    assert body["totals"]["domains"] == 1 and body["totals"]["sources"] == 3
    assert [a["source_id"] for a in body["needs_attention"]] == ["a_v1"]
    assert body["domains"][0]["healthy"] == 1
    assert [r["source_id"] for r in body["activity"]] == ["b_v1", "a_v1"]
    assert body["activity"][0]["source_name"] == "Beta"
    assert body["sync_health"]["label"]


def test_run_detail_has_the_config_snapshot_and_a_404(client: TestClient) -> None:
    store = Store(get_settings().db_path())
    run_id = store.start_run(
        source_id="a_v1", trigger="scheduled", config_json={"source": {"id": "a_v1"}}
    )
    store.finish_run(
        run_id,
        status="success",
        pages_total=1,
        pages_ok=1,
        pages_not_modified=0,
        pages_failed=0,
        summary={"published": True, "missing": {"flagged": 2}, "publish": {"writes": 1}},
    )
    body = client.get(f"/api/registry/runs/{run_id}").json()
    assert body["config"] == {"source": {"id": "a_v1"}}
    assert body["trigger"] == "scheduled" and body["missing"] == {"flagged": 2}
    assert client.get("/api/registry/runs/9999").status_code == 404
    listed = client.get("/api/registry/runs?source_id=a_v1").json()
    assert [r["id"] for r in listed] == [run_id]


def test_palette_search_is_scoped_to_a_domain_and_treats_percent_literally(
    client: TestClient,
) -> None:
    store = Store(get_settings().db_path())
    client.post(
        "/api/registry/domains",
        json={"id": "other", "display_name": "Other", "vault_folder": "Other"},
    )
    client.post(
        "/api/registry/domains/other/sources",
        json={
            "id": "alpha_other",
            "display_name": "Alpha elsewhere",
            "adapter": "aps_toc",
            "vault_subfolder": "Alpha elsewhere",
        },
    )
    _document(store, "a_v1", "one", "Alpha guide", "guide")
    _document(store, "alpha_other", "two", "Alpha elsewhere guide", "guide")
    everywhere = client.get("/api/registry/search?q=alpha").json()
    assert {s["id"] for s in everywhere["sources"]} == {"a_v1", "alpha_other"}
    assert len(everywhere["documents"]) == 2
    scoped = client.get("/api/registry/search?q=alpha&domain_id=aps").json()
    assert [s["id"] for s in scoped["sources"]] == ["a_v1"]
    assert [d["source_id"] for d in scoped["documents"]] == ["a_v1"]
    assert client.get("/api/registry/search?q=%25").json() == {"sources": [], "documents": []}
    assert client.get("/api/registry/search?q=").json() == {"sources": [], "documents": []}
