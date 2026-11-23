from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from apiripple.config import clear_settings_cache, get_settings
from apiripple.web.app import app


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

    with TestClient(app) as client:
        schema = client.get("/api/config/schema")
        assert schema.status_code == 200
        assert "properties" in schema.json()

        put = client.put("/api/config", json={"max_concurrency": 6})
        assert put.status_code == 200
    saved = yaml.safe_load((cfg / "settings.yaml").read_text(encoding="utf-8"))
    assert saved.get("max_concurrency") == 6


def test_config_put_ignores_unchanged_restart_only_fields(tmp_path: Path, monkeypatch) -> None:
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
    (cfg / "settings.yaml").write_text(
        "neo4j_uri: bolt://localhost:7687\nfeature_coaching_decks: false\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("TAS_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("TAS_DISABLE_API_AUTH", "1")
    clear_settings_cache()

    with TestClient(app) as client:
        put = client.put(
            "/api/config",
            json={
                "neo4j_uri": "bolt://localhost:7687",
                "feature_coaching_decks": True,
            },
        )
        assert put.status_code == 200
        features = client.get("/api/system/features")
        assert features.json().get("coaching_decks") is True

    saved = yaml.safe_load((cfg / "settings.yaml").read_text(encoding="utf-8"))
    assert saved.get("feature_coaching_decks") is True


def test_config_put_feature_toggle_without_revalidating_vault_dir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Dashboard must not re-submit an invalid vault_dir when only flags change (U5)."""
    repo = tmp_path / "repo"
    cfg = repo / "config"
    cfg.mkdir(parents=True)
    (cfg / "sources.yaml").write_text(
        yaml.safe_dump(
            {
                "toc_base_url": "https://example.com",
                "page_base_url": "https://example.com/pages",
                "portal_base_url": "https://example.com/portal",
                "sources": [],
            }
        ),
        encoding="utf-8",
    )
    (cfg / "settings.yaml").write_text(
        f"vault_dir: {repo.as_posix()}\nfeature_coaching_decks: false\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("TAS_DATA_DIR", str(repo / "data"))
    monkeypatch.setenv("TAS_DISABLE_API_AUTH", "1")
    clear_settings_cache()

    with TestClient(app) as client:
        put = client.put("/api/config", json={"feature_coaching_decks": True})
        assert put.status_code == 200
    saved = yaml.safe_load((cfg / "settings.yaml").read_text(encoding="utf-8"))
    assert saved.get("feature_coaching_decks") is True


def test_neo4j_password_persisted_to_env_file(tmp_path: Path, monkeypatch) -> None:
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
    (cfg / "settings.yaml").write_text("", encoding="utf-8")
    env_path = tmp_path / ".env"
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("TAS_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("TAS_NEO4J_PASSWORD", raising=False)
    monkeypatch.setattr("apiripple.config_persist.env_file_path", lambda: env_path)
    clear_settings_cache()

    with TestClient(app) as client:
        put = client.put("/api/config", json={"neo4j_password": "graph-secret"})
        assert put.status_code == 200
        got = client.get("/api/config")
        assert got.json()["settings"]["neo4j_password_set"] is True
        assert got.json()["settings"]["neo4j_password"] is None

    assert "APIRIPPLE_NEO4J_PASSWORD=graph-secret" in env_path.read_text(encoding="utf-8")
    clear_settings_cache()
    assert get_settings().neo4j_password == "graph-secret"


def test_cypher_rejects_writes(monkeypatch) -> None:
    from apiripple.graph import neo4j_store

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

    with pytest.raises(ValueError, match="not allowed"):
        neo4j_store.run_cypher_read("CREATE (n:Test) RETURN n")


def test_schedule_persisted(tmp_path: Path, monkeypatch) -> None:
    import apiripple.web.scheduler as sched_mod

    sched_mod._scheduler = None
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    clear_settings_cache()

    with TestClient(app) as client:
        r = client.put(
            "/api/schedule",
            json={
                "mode": "interval",
                "interval_minutes": 120,
                "cron": "0 3 * * 1",
                "enabled": True,
            },
        )
        assert r.status_code == 200
        g = client.get("/api/schedule")
        assert g.json()["interval_minutes"] == 120
        assert g.json()["enabled"] is True
