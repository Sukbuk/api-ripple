from __future__ import annotations

from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from tas_sync.config import clear_settings_cache, get_settings
from tas_sync.path_safety import ensure_path_owned
from tas_sync.store.db import Store
from tas_sync.web.app import app


def test_vault_tree_and_file(tmp_path: Path, monkeypatch) -> None:
    cfg = tmp_path / "config"
    cfg.mkdir()
    data = tmp_path / "data"
    data.mkdir()
    vault = tmp_path / "vault"
    ensure_path_owned(vault)
    notes = vault / "Notes"
    notes.mkdir()
    (notes / "Hello.md").write_text("# Hello\n\nUser note.\n", encoding="utf-8")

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

    client = TestClient(app)
    tree = client.get("/api/vault/tree")
    assert tree.status_code == 200
    nodes = tree.json()["nodes"]
    assert any(n["label"] == "Notes" for n in nodes)

    file_res = client.get("/api/vault/file", params={"path": "Notes/Hello.md"})
    assert file_res.status_code == 200
    body = file_res.json()
    assert "Hello" in body["content"]
    assert body["owner"] == "user"

    store = Store(get_settings().db_path())
    store.upsert_note_index("Notes/Hello.md", title="Hello note", kind="user", mtime=1.0)
    search = client.get("/api/vault/search", params={"q": "Hello"})
    assert search.status_code == 200
    items = search.json()["items"]
    assert any(i["note_path"] == "Notes/Hello.md" for i in items)


def test_vault_tree_truncates_large_folder(tmp_path: Path, monkeypatch) -> None:
    cfg = tmp_path / "config"
    cfg.mkdir()
    data = tmp_path / "data"
    data.mkdir()
    vault = tmp_path / "vault"
    ensure_path_owned(vault)
    bulk = vault / "Bulk"
    bulk.mkdir()
    for i in range(250):
        (bulk / f"note-{i:03d}.md").write_text(f"# {i}\n", encoding="utf-8")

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

    client = TestClient(app)
    res = client.get("/api/vault/tree", params={"path": "Bulk", "depth": 1})
    assert res.status_code == 200
    body = res.json()
    assert body["truncated"] is True
    assert body["total"] == 250
    assert len(body["nodes"]) == 200
