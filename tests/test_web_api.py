from __future__ import annotations

import os
from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from tas_sync.config import clear_settings_cache, get_settings
from tas_sync.web.app import app


def test_config_schema_and_yaml_roundtrip(tmp_path: Path, monkeypatch) -> None:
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
    (cfg / "settings.yaml").write_text("max_concurrency: 4\n", encoding="utf-8")
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("TAS_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("TAS_MAX_CONCURRENCY", raising=False)
    clear_settings_cache()

    client = TestClient(app)
    schema = client.get("/api/config/schema")
    assert schema.status_code == 200
    assert "properties" in schema.json()

    put = client.put("/api/config", json={"max_concurrency": 6})
    assert put.status_code == 200
    clear_settings_cache()
    assert get_settings().max_concurrency == 6


def test_cypher_rejects_writes(monkeypatch) -> None:
    from tas_sync.graph import neo4j_store

    class _Session:
        def execute_read(self, fn):
            return fn(_Tx())

    class _Tx:
        def run(self, _q, timeout=30.0):
            raise RuntimeError("write in read transaction")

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
    try:
        neo4j_store.run_cypher_read("CREATE (n:Test) RETURN n")
        assert False, "expected RuntimeError"
    except RuntimeError as exc:
        assert "write" in str(exc).lower()


def test_schedule_persisted(tmp_path: Path, monkeypatch) -> None:
    import tas_sync.web.scheduler as sched_mod

    sched_mod._scheduler = None
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    clear_settings_cache()

    class _FakeJob:
        next_run_time = None

    class _FakeSched:
        running = True

        def get_job(self, _id: str) -> None:
            return None

        def remove_all_jobs(self) -> None:
            return None

        def add_job(self, *_a, **_k) -> _FakeJob:
            return _FakeJob()

    fake = _FakeSched()
    monkeypatch.setattr("tas_sync.web.scheduler.init_scheduler", lambda: fake)
    monkeypatch.setattr("tas_sync.web.app.init_scheduler", lambda: fake)

    client = TestClient(app)
    r = client.put("/api/schedule", json={"mode": "interval", "interval_minutes": 120, "cron": "0 3 * * 1", "enabled": True})
    assert r.status_code == 200
    g = client.get("/api/schedule")
    assert g.json()["interval_minutes"] == 120
    assert g.json()["enabled"] is True
