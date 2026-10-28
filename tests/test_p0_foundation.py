from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from apiripple.config import clear_settings_cache, get_settings
from apiripple.graph import neo4j_store
from apiripple.path_safety import PATH_MARKER, validate_path_updates
from apiripple.store.db import Store, utc_now_iso
from apiripple.web.app import app


def test_settings_env_beats_yaml(tmp_path: Path, monkeypatch) -> None:
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "sources.yaml").write_text(
        yaml.safe_dump(
            {
                "toc_base_url": "https://example.com",
                "page_base_url": "https://example.com/pages",
                "portal_base_url": "https://example.com/portal",
                "sources": [{"id": "test_api", "title": "Test", "enabled": True}],
            }
        ),
        encoding="utf-8",
    )
    (cfg / "settings.yaml").write_text("neo4j_uri: bolt://yaml:7687\n", encoding="utf-8")
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("TAS_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("TAS_NEO4J_URI", "bolt://env:7687")
    clear_settings_cache()
    assert get_settings().neo4j_uri == "bolt://env:7687"


def test_job_queues_when_worker_busy(tmp_path: Path, monkeypatch) -> None:
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    clear_settings_cache()
    with TestClient(app) as client:
        store = Store(get_settings().db_path())
        store.init_schema()
        job_id = store.create_job("sync", {})
        store.update_job(job_id, status="running", started_at=utc_now_iso())
        r = client.post("/api/jobs", json={"kind": "sync", "params": {}})
        assert r.status_code == 201
        assert r.json()["status"] == "queued"
        assert store.queued_job_count() == 1


def test_stale_running_job_recovered_on_startup(tmp_path: Path, monkeypatch) -> None:
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    clear_settings_cache()
    store = Store(get_settings().db_path())
    store.init_schema()
    job_id = store.create_job("graph_rebuild", {})
    store.update_job(job_id, status="running", started_at=utc_now_iso())

    with TestClient(app) as client:
        client.get("/api/system/health")

    job = store.get_job(job_id)
    assert job is not None
    assert job["status"] == "interrupted"


def test_path_validation_requires_marker(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "user-note.md").write_text("hello", encoding="utf-8")
    try:
        validate_path_updates({"vault_dir": str(vault)})
        assert False, "expected ValueError"
    except ValueError as exc:
        assert PATH_MARKER in str(exc)


def test_cypher_rejects_obvious_writes(monkeypatch) -> None:
    class _Session:
        def execute_read(self, fn):
            return fn(_Tx())

    class _Tx:
        def run(self, _q, timeout=30.0):
            raise RuntimeError("write in read tx")

    class _Driver:
        def session(self, database=None):
            return _SessionCtx()

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return None

    class _SessionCtx:
        def __enter__(self):
            return _Session()

        def __exit__(self, *_a):
            return None

    monkeypatch.setattr(neo4j_store, "_driver", lambda _s: _Driver())
    with pytest.raises(ValueError, match="not allowed"):
        neo4j_store.run_cypher_read("CREATE (n:Test) RETURN n")
