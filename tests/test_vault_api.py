from __future__ import annotations

from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from apiripple.config import clear_settings_cache, get_settings
from apiripple.path_safety import ensure_path_owned
from apiripple.store.db import Store
from apiripple.web.app import app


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


def test_vault_manifest_many_batch(tmp_path: Path, monkeypatch) -> None:
    cfg = tmp_path / "config"
    cfg.mkdir()
    data = tmp_path / "data"
    data.mkdir()
    vault = tmp_path / "vault"
    ensure_path_owned(vault)
    (vault / "a.md").write_text("# a\n", encoding="utf-8")
    (vault / "b.md").write_text("# b\n", encoding="utf-8")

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
    store = Store(get_settings().db_path())
    store.init_schema()
    store.upsert_vault_manifest("a.md", page_id=None, owner="user", generated_sha=None)
    store.upsert_vault_manifest("b.md", page_id="p1", owner="tool", generated_sha="abc")

    many = store.get_vault_manifest_many(["a.md", "b.md", "missing.md"])
    assert many["a.md"]["owner"] == "user"
    assert many["b.md"]["page_id"] == "p1"
    assert "missing.md" not in many


def test_vault_tree_folders_first_and_paging(tmp_path: Path, monkeypatch) -> None:
    cfg = tmp_path / "config"
    cfg.mkdir()
    data = tmp_path / "data"
    data.mkdir()
    vault = tmp_path / "vault"
    ensure_path_owned(vault)
    mixed = vault / "Mixed"
    mixed.mkdir()
    (mixed / "zebra.md").write_text("# z\n", encoding="utf-8")
    (mixed / "alpha.md").write_text("# a\n", encoding="utf-8")
    (mixed / "Sub").mkdir()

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
    res = client.get("/api/vault/tree", params={"path": "Mixed", "limit": 2, "offset": 0})
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 3
    assert body["next_offset"] == 2
    labels = [n["label"] for n in body["nodes"]]
    assert labels[0] == "Sub"
    assert len(labels) == 2

    page2 = client.get("/api/vault/tree", params={"path": "Mixed", "limit": 2, "offset": 2})
    assert page2.status_code == 200
    assert page2.json()["next_offset"] is None
    assert len(page2.json()["nodes"]) == 1


def test_vault_file_rejects_binary_and_huge(tmp_path: Path, monkeypatch) -> None:
    cfg = tmp_path / "config"
    cfg.mkdir()
    data = tmp_path / "data"
    data.mkdir()
    vault = tmp_path / "vault"
    ensure_path_owned(vault)
    (vault / "pic.png").write_bytes(b"\x89PNG\r\n")
    huge = vault / "Huge.md"
    huge.write_bytes(b"x" * (2 * 1024 * 1024 + 1))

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
    assert client.get("/api/vault/file", params={"path": "pic.png"}).status_code == 415
    assert client.get("/api/vault/file", params={"path": "Huge.md"}).status_code == 413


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
    res = client.get("/api/vault/tree", params={"path": "Bulk", "limit": 200, "offset": 0})
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 250
    assert body["next_offset"] == 200
    assert len(body["nodes"]) == 200

    res2 = client.get("/api/vault/tree", params={"path": "Bulk", "limit": 200, "offset": 200})
    assert res2.status_code == 200
    assert res2.json()["next_offset"] is None
    assert len(res2.json()["nodes"]) == 50
