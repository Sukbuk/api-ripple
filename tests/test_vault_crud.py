from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from apiripple.config import clear_settings_cache, get_settings
from apiripple.path_safety import ensure_path_owned
from apiripple.store.db import Store
from apiripple.web.app import app


@contextmanager
def _client(tmp_path: Path, monkeypatch) -> Iterator[TestClient]:
    cfg = tmp_path / "config"
    cfg.mkdir()
    data = tmp_path / "data"
    data.mkdir()
    vault = tmp_path / "vault"
    ensure_path_owned(vault)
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
    (cfg / "settings.yaml").write_text(f"vault_dir: {vault.as_posix()}\n", encoding="utf-8")
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    monkeypatch.setenv("TAS_DISABLE_API_AUTH", "1")
    clear_settings_cache()
    Store(get_settings().db_path()).init_schema()
    with TestClient(app) as client:
        yield client


def test_vault_create_rename_delete_restore(tmp_path: Path, monkeypatch) -> None:
    with _client(tmp_path, monkeypatch) as client:
        created = client.post("/api/vault/file", json={"path": "Draft.md", "content": "# Hi\n"})
        assert created.status_code == 200
        path = created.json()["path"]
        assert path == "Draft.md"

        moved = client.patch(
            "/api/vault/file",
            json={"from_path": "Draft.md", "to_path": "Notes/Renamed.md", "rewrite_links": False},
        )
        assert moved.status_code == 200

        deleted = client.delete("/api/vault/file", params={"path": "Notes/Renamed.md"})
        assert deleted.status_code == 200
        body = deleted.json()
        restore = client.post(
            "/api/vault/trash/restore",
            json={"trash_key": body["trash_key"], "original_path": body["original_path"]},
        )
        assert restore.status_code == 200
        assert restore.json()["path"] == "Notes/Renamed.md"


def test_vault_create_folder(tmp_path: Path, monkeypatch) -> None:
    with _client(tmp_path, monkeypatch) as client:
        res = client.post("/api/vault/folder", json={"path": "", "name": "Projects"})
        assert res.status_code == 200
        assert res.json()["path"] == "Projects"
