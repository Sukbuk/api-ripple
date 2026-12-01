"""CMS-push settings: the dedicated validator and persistence through the config API."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from apiripple.cms.settings_validate import validate_cms_settings
from apiripple.config import clear_settings_cache, get_settings
from apiripple.path_safety import PATH_MARKER
from apiripple.store.db import Store
from apiripple.web.app import app


def _make_hydration_repo(root: Path) -> Path:
    (root / "src").mkdir(parents=True)
    (root / "src" / "cli.mjs").write_text("// cli", encoding="utf-8")
    return root


def _make_cms_repo(root: Path) -> Path:
    (root / "content" / "apis").mkdir(parents=True)
    (root / "data" / "generated").mkdir(parents=True)
    return root


# --- validator unit tests ---------------------------------------------------------------------

def test_validator_accepts_a_well_formed_cms_repo(tmp_path: Path):
    cms = _make_cms_repo(tmp_path / "cms")
    validate_cms_settings({"cms_repo_path": str(cms)})  # does not raise


def test_validator_rejects_a_directory_missing_the_cms_markers(tmp_path: Path):
    (tmp_path / "empty").mkdir()
    with pytest.raises(ValueError, match="does not look like"):
        validate_cms_settings({"cms_repo_path": str(tmp_path / "empty")})


def test_validator_rejects_a_hydration_dir_without_cli(tmp_path: Path):
    (tmp_path / "h").mkdir()
    with pytest.raises(ValueError, match="aps-hydration"):
        validate_cms_settings({"hydration_repo_path": str(tmp_path / "h")})


def test_validator_skips_empty_values(tmp_path: Path):
    validate_cms_settings({"cms_repo_path": "", "hydration_repo_path": None})  # does not raise


# --- persistence through the API --------------------------------------------------------------

@contextmanager
def _client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    data = tmp_path / "data"
    vault = data / "vault"
    cfg = tmp_path / "config"
    for p in (data, vault, cfg):
        p.mkdir(parents=True)
    (vault / PATH_MARKER).write_text("test", encoding="utf-8")
    (cfg / "settings.yaml").write_text(f"vault_dir: {vault.as_posix()}\n", encoding="utf-8")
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
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    monkeypatch.setenv("TAS_VAULT_DIR", str(vault))
    monkeypatch.setenv("TAS_DISABLE_API_AUTH", "1")
    monkeypatch.setenv("TAS_TEST_ALLOW_HOSTS", "testserver")
    clear_settings_cache()
    Store(get_settings().db_path()).init_schema()
    with TestClient(app) as client:
        yield client


def test_feature_flag_and_valid_paths_persist(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    cms = _make_cms_repo(tmp_path / "cms")
    hyd = _make_hydration_repo(tmp_path / "hyd")
    with _client(tmp_path, monkeypatch) as client:
        resp = client.put(
            "/api/config",
            json={
                "feature_cms_push": True,
                "cms_repo_path": str(cms),
                "hydration_repo_path": str(hyd),
            },
        )
        assert resp.status_code == 200, resp.text
        got = client.get("/api/config").json()["settings"]
        assert got["feature_cms_push"] is True
        assert got["cms_repo_path"] == str(cms)
        assert got["hydration_repo_path"] == str(hyd)
        assert client.get("/api/system/features").json()["cms_push"] is True


def test_an_invalid_cms_path_is_rejected_with_400(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    with _client(tmp_path, monkeypatch) as client:
        resp = client.put("/api/config", json={"cms_repo_path": str(tmp_path / "nope")})
        assert resp.status_code == 400
        assert "cms_repo_path" in resp.text
