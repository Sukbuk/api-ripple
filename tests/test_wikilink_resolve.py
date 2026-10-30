from __future__ import annotations

from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from apiripple.config import clear_settings_cache, get_settings
from apiripple.path_safety import ensure_path_owned
from apiripple.store.db import Store
from apiripple.vault.wikilink_resolve import resolve_wikilink
from apiripple.web.app import app


def _setup(tmp_path: Path, monkeypatch) -> tuple[TestClient, Store, Path]:
    cfg = tmp_path / "config"
    cfg.mkdir()
    data = tmp_path / "data"
    data.mkdir()
    vault = tmp_path / "vault"
    ensure_path_owned(vault)
    notes = vault / "APS"
    notes.mkdir()
    (notes / "Target.md").write_text("# Target\n\n[[Other]]\n", encoding="utf-8")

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
    store.upsert_note_index("APS/Target.md", title="Target", kind="tool", mtime=1.0)
    return TestClient(app), store, vault


def test_resolve_wikilink_by_path_and_title(tmp_path: Path, monkeypatch) -> None:
    client, store, vault = _setup(tmp_path, monkeypatch)
    assert resolve_wikilink(store, vault, "APS/Target.md") == "APS/Target.md"
    assert resolve_wikilink(store, vault, "Target") == "APS/Target.md"

    res = client.get("/api/vault/resolve", params={"link": "Target"})
    assert res.status_code == 200
    assert res.json()["path"] == "APS/Target.md"


def test_vault_file_includes_links_and_backlinks(tmp_path: Path, monkeypatch) -> None:
    client, store, _vault = _setup(tmp_path, monkeypatch)
    store.upsert_note_index("APS/Source.md", title="Source", kind="user", mtime=1.0)
    store.replace_note_links("APS/Source.md", ["APS/Target.md"])

    file_res = client.get("/api/vault/file", params={"path": "APS/Target.md"})
    assert file_res.status_code == 200
    body = file_res.json()
    assert body["backlinks"] == ["APS/Source.md"]
    assert any(link["raw"] == "Other" for link in body["links"])
