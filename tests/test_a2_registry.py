"""A2: registry tables, repo rules and the idempotent APS import."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
import yaml

from apiripple.config import SourceConfig, SourcesFile
from apiripple.registry.importer import APS_DOMAIN_ID, import_aps_sources
from apiripple.registry.repo import (
    ConflictError,
    NotFoundError,
    RegistryError,
    RegistryRepo,
    StaleRevisionError,
)
from apiripple.registry.urls import UnsafeUrlError, canonicalize_url, validate_allowed_host
from apiripple.store import migrate_runner
from apiripple.store.db import Store

REPO_ROOT = Path(__file__).parents[1]


@pytest.fixture
def store(tmp_path: Path) -> Store:
    s = Store(tmp_path / "t.db")
    s.init_schema()
    return s


def _sources(*ids: str, enabled: bool = True) -> SourcesFile:
    return SourcesFile(
        toc_base_url="https://toc.example.com/x",
        page_base_url="https://pages.example.com/x",
        portal_base_url="https://portal.example.com/en/docs",
        sources=[SourceConfig(id=i, title=f"Title {i}", enabled=enabled) for i in ids],
    )


def test_shipped_sources_yaml_imports_every_source(store: Store) -> None:
    # The packaged default; the repo-root config/ is the owner's untracked live config.
    shipped = REPO_ROOT / "source" / "apiripple" / "defaults" / "config" / "sources.yaml"
    data = yaml.safe_load(shipped.read_text(encoding="utf-8"))
    sf = SourcesFile.model_validate(data)
    result = import_aps_sources(store, sf)
    repo = RegistryRepo(store)
    assert result.collisions == []
    assert len(result.created) == len(sf.sources)
    assert {s["id"] for s in repo.list_sources(domain_id=APS_DOMAIN_ID)} == {
        s.id for s in sf.sources
    }
    assert repo.require_domain(APS_DOMAIN_ID)["vault_folder"] == "APS"


def test_import_is_idempotent_and_keeps_edits(store: Store) -> None:
    sf = _sources("a_v1", "b_v1")
    first = import_aps_sources(store, sf)
    assert first.created == ["a_v1", "b_v1"] and first.domain_created
    repo = RegistryRepo(store)
    src = repo.require_source("a_v1")
    repo.update_source("a_v1", src["revision"], {"display_name": "Renamed", "enabled": False})
    counts = _counts(store)
    second = import_aps_sources(store, sf)
    assert second.created == [] and second.existing == ["a_v1", "b_v1"] and not second.changed
    assert _counts(store) == counts
    edited = repo.require_source("a_v1")
    assert edited["display_name"] == "Renamed" and edited["enabled"] is False


def test_import_registers_toc_target_and_hosts(store: Store) -> None:
    import_aps_sources(store, _sources("a_v1"))
    repo = RegistryRepo(store)
    src = repo.require_source("a_v1")
    assert src["allowed_hosts"] == ["pages.example.com", "portal.example.com", "toc.example.com"]
    targets = repo.list_targets("a_v1")
    assert [(t["role"], t["url"]) for t in targets] == [("toc", "https://toc.example.com/x/a_v1.json")]


def test_dry_run_writes_nothing(store: Store) -> None:
    result = import_aps_sources(store, _sources("a_v1"), dry_run=True)
    assert result.created == ["a_v1"]
    assert _counts(store) == (0, 0, 0)


def test_folder_collision_is_reported_not_raised(store: Store) -> None:
    sf = _sources("a_v1")
    sf.sources.append(SourceConfig(id="a_v2", title="Title a_v1"))
    result = import_aps_sources(store, sf)
    assert result.created == ["a_v1"] and result.collisions == ["a_v2"]


@pytest.mark.parametrize(
    "host",
    [
        "127.0.0.1", "10.0.0.0", "192.168.1.5", "169.254.169.254",
        "localhost", "[::1]", "foo.local", "0.0.0.0",
    ],
)
def test_private_hosts_are_always_denied(store: Store, host: str) -> None:
    repo = RegistryRepo(store)
    repo.create_domain("d", "D", "D")
    with pytest.raises(UnsafeUrlError):
        repo.create_source("s", "d", "S", "aps_toc", "S", allowed_hosts=[host])
    assert repo.get_source("s") is None
    with pytest.raises(UnsafeUrlError):
        validate_allowed_host(host)


def test_target_urls_are_canonical_and_deduplicated(store: Store) -> None:
    repo = RegistryRepo(store)
    repo.create_domain("d", "D", "D")
    repo.create_source("s", "d", "S", "openapi", "S")
    one = repo.add_target("s", "spec", "HTTPS://Example.com:443/api/spec.json#top")
    two = repo.add_target("s", "spec", "https://example.com/api/spec.json")
    assert one["id"] == two["id"] and len(repo.list_targets("s")) == 1
    for bad in ("ftp://example.com/x", "https://user:pw@example.com/", "http://127.0.0.1/x"):
        with pytest.raises(UnsafeUrlError):
            canonicalize_url(bad)


def test_immutable_fields_and_stale_revisions(store: Store) -> None:
    repo = RegistryRepo(store)
    repo.create_domain("d", "D", "D")
    src = repo.create_source("s", "d", "S", "openapi", "S")
    for field_name in ("id", "adapter", "vault_subfolder", "domain_id"):
        with pytest.raises(RegistryError):
            repo.update_source("s", src["revision"], {field_name: "x"})
    updated = repo.update_source("s", src["revision"], {"display_name": "New"})
    assert updated["revision"] == src["revision"] + 1
    with pytest.raises(StaleRevisionError):
        repo.update_source("s", src["revision"], {"display_name": "Late"})
    with pytest.raises(NotFoundError):
        repo.update_source("missing", 1, {"display_name": "x"})
    with pytest.raises(RegistryError):
        repo.update_domain("d", 1, {"vault_folder": "Other"})


def test_duplicate_ids_and_folders_conflict(store: Store) -> None:
    repo = RegistryRepo(store)
    repo.create_domain("d", "D", "D")
    repo.create_source("s", "d", "S", "openapi", "Folder")
    with pytest.raises(ConflictError):
        repo.create_source("s", "d", "S2", "openapi", "Other")
    with pytest.raises(ConflictError):
        repo.create_source("t", "d", "T", "openapi", "Folder")
    with pytest.raises(ConflictError):
        repo.create_domain("e", "E", "D")
    with pytest.raises(NotFoundError):
        repo.create_source("u", "nope", "U", "openapi", "U")


def test_archive_and_restore_keep_the_row(store: Store) -> None:
    repo = RegistryRepo(store)
    repo.create_domain("d", "D", "D")
    repo.create_source("s", "d", "S", "openapi", "S")
    repo.set_source_archived("s", True)
    assert repo.list_sources() == []
    assert len(repo.list_sources(include_archived=True)) == 1
    assert repo.set_source_archived("s", False)["archived_at"] is None


def test_migrations_are_discovered_with_checksums(store: Store, tmp_path: Path) -> None:
    assert 7 in migrate_runner.discover_migrations()
    conn = sqlite3.connect(store.db_path)
    rows = conn.execute("SELECT version, checksum FROM schema_migrations").fetchall()
    assert rows and all(checksum for _, checksum in rows)
    conn.execute("UPDATE schema_migrations SET checksum = 'tampered' WHERE version = 7")
    conn.commit()
    with pytest.raises(migrate_runner.MigrationChecksumError):
        migrate_runner.apply_sql_migrations(conn)
    conn.close()


def test_fresh_db_migration_skips_pre_backup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[int] = []
    monkeypatch.setattr(migrate_runner, "_backup_db", lambda _c: calls.append(1) or None)
    store = Store(tmp_path / "state.db")
    store.init_schema()
    assert calls == []


def test_legacy_migration_rows_are_backfilled(store: Store) -> None:
    conn = sqlite3.connect(store.db_path)
    conn.execute("UPDATE schema_migrations SET checksum = NULL")
    conn.commit()
    assert migrate_runner.apply_sql_migrations(conn) == []
    nulls = conn.execute("SELECT COUNT(*) FROM schema_migrations WHERE checksum IS NULL").fetchone()
    assert nulls[0] == 0
    conn.close()


def _counts(store: Store) -> tuple[int, int, int]:
    with store.connect() as conn:
        return tuple(  # type: ignore[return-value]
            conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in ("domains", "sources", "source_targets")
        )
