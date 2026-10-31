"""A2: config export/import safety and ``migrate v4`` verification."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from apiripple.config import SourceConfig, SourcesFile, clear_settings_cache
from apiripple.migrate import v4
from apiripple.registry.config_io import export_registry, import_registry
from apiripple.registry.importer import import_aps_sources
from apiripple.registry.repo import RegistryError, RegistryRepo
from apiripple.store.db import Store


@pytest.fixture
def repo(tmp_path: Path) -> RegistryRepo:
    store = Store(tmp_path / "t.db")
    store.init_schema()
    return RegistryRepo(store)


def _seed(repo: RegistryRepo) -> None:
    repo.create_domain("d", "D", "D", schedule={"mode": "interval", "minutes": 60})
    repo.create_source(
        "s", "d", "S", "aps_toc", "S", allowed_hosts=["example.com"], enabled=True
    )
    repo.add_target("s", "toc", "https://example.com/s.json", label="S")


def test_export_round_trips_into_an_empty_registry(repo: RegistryRepo, tmp_path: Path) -> None:
    _seed(repo)
    text = export_registry(repo)
    assert "password" not in text and yaml.safe_load(text)["schema_version"] == 1
    other = Store(tmp_path / "other.db")
    other.init_schema()
    target = RegistryRepo(other)
    report = import_registry(target, text, dry_run=False)
    assert report.domains_created == ["d"] and report.sources_created == ["s"]
    # A fresh source has no consented host, so its target is held back, never auto-allowed.
    assert report.needs_host_consent == ["s: example.com"] and report.targets_created == 0
    src = target.require_source("s")
    assert src["enabled"] is False and src["allowed_hosts"] == []
    assert target.list_targets("s") == []


def test_import_never_adds_hosts_or_changes_existing(repo: RegistryRepo) -> None:
    _seed(repo)
    before = repo.require_source("s")
    doc = {
        "schema_version": 1,
        "domains": [
            {
                "id": "d",
                "display_name": "Hijacked",
                "vault_folder": "D",
                "sources": [
                    {
                        "id": "s",
                        "display_name": "Hijacked",
                        "adapter": "aps_toc",
                        "vault_subfolder": "S",
                        "allowed_hosts": ["127.0.0.1", "10.0.0.0/8"],
                        "targets": [
                            {"role": "toc", "url": "http://127.0.0.1/x.json"},
                            {"role": "toc", "url": "https://evil.test/x.json"},
                            {"role": "toc", "url": "https://example.com/other.json"},
                        ],
                    }
                ],
            }
        ],
    }
    report = import_registry(repo, yaml.safe_dump(doc), dry_run=False)
    after = repo.require_source("s")
    assert after["allowed_hosts"] == ["example.com"] == before["allowed_hosts"]
    assert after["display_name"] == "S" and repo.require_domain("d")["display_name"] == "D"
    assert report.needs_host_consent == ["s: evil.test"]
    assert any("127.0.0.1" in e for e in report.errors)
    assert report.targets_created == 1
    assert {t["url"] for t in repo.list_targets("s")} == {
        "https://example.com/s.json",
        "https://example.com/other.json",
    }


def test_dry_run_and_bad_input_write_nothing(repo: RegistryRepo) -> None:
    doc = {
        "schema_version": 1,
        "domains": [{"id": "n", "display_name": "N", "vault_folder": "N", "sources": []}],
    }
    report = import_registry(repo, yaml.safe_dump(doc), dry_run=True)
    assert report.domains_created == ["n"] and repo.get_domain("n") is None
    for bad in ("{", "[]", "schema_version: 2"):
        with pytest.raises(RegistryError):
            import_registry(repo, bad)
    unknown = {
        "schema_version": 1,
        "domains": [
            {
                "id": "n",
                "display_name": "N",
                "vault_folder": "N",
                "sources": [
                    {
                        "id": "x",
                        "display_name": "X",
                        "adapter": "nope",
                        "vault_subfolder": "X",
                    }
                ],
            }
        ],
    }
    report = import_registry(repo, yaml.safe_dump(unknown), dry_run=False)
    assert report.errors and repo.get_source("x") is None


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data, cfg = tmp_path / "data", tmp_path / "config"
    data.mkdir()
    cfg.mkdir()
    (cfg / "sources.yaml").write_text(
        yaml.safe_dump(
            {
                "toc_base_url": "https://toc.example.com",
                "page_base_url": "https://pages.example.com",
                "portal_base_url": "https://portal.example.com/en/docs",
                "sources": [{"id": "a_v1", "title": "Alpha", "enabled": True}],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    monkeypatch.setenv("TAS_VAULT_DIR", str(data / "vault"))
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    clear_settings_cache()
    yield data
    clear_settings_cache()


def _legacy_db(data: Path, notes: dict[str, str]) -> Path:
    """A database with pages but no registry tables applied yet (as before A2)."""
    import sqlite3

    db = data / "state.db"
    store = Store(db)
    store.init_schema()
    conn = sqlite3.connect(db)
    for n, (page_id, note) in enumerate(notes.items()):
        conn.execute(
            "INSERT INTO page_registry (page_id, page_key, source_id, note_path, updated_at) "
            "VALUES (?, ?, 'a_v1', ?, 'now')",
            (page_id, f"k{n}", note),
        )
    conn.commit()
    conn.close()
    return db


def test_migrate_v4_dry_run_leaves_the_real_db_untouched(workspace: Path) -> None:
    db = _legacy_db(workspace, {"a_v1:one": "APS/Alpha/One.md", "a_v1:two": "APS/Alpha/x/Two.md"})
    import sqlite3

    conn = sqlite3.connect(db)
    conn.execute("DELETE FROM sources")
    conn.execute("DELETE FROM domains")
    conn.commit()
    conn.close()
    before = db.read_bytes()
    assert v4.run_migration_v4(dry_run=True) == 0
    assert db.read_bytes() == before


def test_migrate_v4_apply_imports_and_keeps_fingerprint(workspace: Path) -> None:
    db = _legacy_db(workspace, {"a_v1:one": "APS/Alpha/One.md"})
    fp = v4.fingerprint(db)
    assert v4.run_migration_v4(dry_run=False) == 0
    assert v4.fingerprint(db) == fp
    repo = RegistryRepo(Store(db))
    assert [s["id"] for s in repo.list_sources()] == ["a_v1"]
    assert v4.run_migration_v4(dry_run=False) == 0
    assert len(repo.list_sources()) == 1


def test_migrate_v4_blocks_on_path_outside_source_folder(workspace: Path) -> None:
    _legacy_db(
        workspace,
        {
            "a_v1:one": "APS/Alpha/One.md",
            "a_v1:two": "APS/Alpha/Two.md",
            "a_v1:stale": "APS/Old Name/Stale.md",
        },
    )
    assert v4.run_migration_v4(dry_run=True) == 1


def test_migrate_v4_blocks_on_pages_for_unknown_sources(workspace: Path) -> None:
    import sqlite3

    db = _legacy_db(workspace, {"a_v1:one": "APS/Alpha/One.md"})
    conn = sqlite3.connect(db)
    conn.execute(
        "INSERT INTO page_registry (page_id, page_key, source_id, note_path, updated_at) "
        "VALUES ('gone_v1:p', 'kx', 'gone_v1', 'APS/Gone/P.md', 'now')"
    )
    conn.commit()
    conn.close()
    assert v4.run_migration_v4(dry_run=True) == 1


def test_importer_collision_blocks_migration(workspace: Path) -> None:
    sf = SourcesFile(
        toc_base_url="https://t.example.com",
        page_base_url="https://p.example.com",
        portal_base_url="https://x.example.com",
        sources=[SourceConfig(id="a", title="Same"), SourceConfig(id="b", title="Same")],
    )
    store = Store(workspace / "c.db")
    store.init_schema()
    assert import_aps_sources(store, sf).collisions == ["b"]


def test_import_uses_the_folder_notes_already_live_in(workspace: Path) -> None:
    """The TOC api_title can differ from sources.yaml title; the notes win."""
    db = _legacy_db(
        workspace,
        {"a_v1:one": "APS/Renamed Upstream/One.md", "a_v1:two": "APS/Renamed Upstream/g/Two.md"},
    )
    assert v4.run_migration_v4(dry_run=False) == 0
    assert RegistryRepo(Store(db)).require_source("a_v1")["vault_subfolder"] == "Renamed Upstream"
