"""A fresh desktop install starts the server against an empty workspace (no `apiripple init`)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apiripple.config import clear_settings_cache
from apiripple.web.app import app


def test_server_startup_seeds_missing_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = tmp_path / "config"
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("TAS_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("TAS_VAULT_DIR", str(tmp_path / "vault"))
    clear_settings_cache()

    with TestClient(app) as client:
        assert client.get("/api/sources").status_code == 200
        assert client.get("/api/dashboard").status_code == 200

    assert (cfg / "sources.yaml").is_file()
    assert (cfg / "settings.yaml").is_file()


def test_startup_seeding_keeps_existing_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "sources.yaml").write_text(
        "toc_base_url: https://example.com\n"
        "page_base_url: https://example.com\n"
        "portal_base_url: https://example.com\n"
        "sources: []\n",
        encoding="utf-8",
    )
    before = (cfg / "sources.yaml").read_bytes()
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("TAS_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("TAS_VAULT_DIR", str(tmp_path / "vault"))
    clear_settings_cache()

    with TestClient(app):
        pass

    assert (cfg / "sources.yaml").read_bytes() == before
