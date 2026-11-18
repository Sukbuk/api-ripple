from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from apiripple.config import clear_settings_cache, get_settings
from apiripple.graph import neo4j_store
from apiripple.path_safety import PATH_MARKER
from apiripple.pipeline.missing import decide_missing
from apiripple.pipeline.source_run import _whole_source
from apiripple.sources.scope import SourceScope
from apiripple.store.db import Store
from apiripple.web.app import app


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


def test_api_rejects_foreign_host(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _client(tmp_path, monkeypatch) as client:
        r = client.get("/api/config", headers={"Host": "evil.example"})
    assert r.status_code == 403


def test_api_rejects_foreign_origin_on_put(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _client(tmp_path, monkeypatch) as client:
        r = client.put(
            "/api/config",
            json={"max_concurrency": 4},
            headers={"Origin": "http://evil.example"},
        )
        assert r.status_code == 403


def test_config_rejects_restart_only_fields(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _client(tmp_path, monkeypatch) as client:
        r = client.put("/api/config", json={"ui_bind_host": "0.0.0.0"})
        assert r.status_code == 403


def test_config_vault_dir_saves_without_runtime_apply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
  # Vault path is env-bound in the default test client fixture; yaml-only for this case.
    cfg = tmp_path / "config"
    data = tmp_path / "data"
    vault = data / "vault"
    for p in (data, vault, cfg):
        p.mkdir(parents=True)
    (vault / PATH_MARKER).write_text("test", encoding="utf-8")
    (cfg / "settings.yaml").write_text(
        f"vault_dir: {vault.as_posix()}\n",
        encoding="utf-8",
    )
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
    monkeypatch.delenv("TAS_VAULT_DIR", raising=False)
    monkeypatch.delenv("APIRIPPLE_VAULT_DIR", raising=False)
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    monkeypatch.setenv("TAS_DISABLE_API_AUTH", "1")
    monkeypatch.setenv("TAS_TEST_ALLOW_HOSTS", "testserver")
    clear_settings_cache()
    new_vault = tmp_path / "vault-b"
    new_vault.mkdir()
    (new_vault / PATH_MARKER).write_text("test", encoding="utf-8")
    before = get_settings().resolved_vault_dir()
    with TestClient(app) as client:
        r = client.put("/api/config", json={"vault_dir": str(new_vault)})
        assert r.status_code == 200
        body = r.json()
        assert body.get("restart_required") is True
        assert "vault_dir" in body.get("restart_fields", [])
        assert get_settings().resolved_vault_dir() == before
    text = (cfg / "settings.yaml").read_text(encoding="utf-8")
    assert str(new_vault) in text


def test_vault_put_rejects_non_markdown(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _client(tmp_path, monkeypatch) as client:
        settings = get_settings()
        plugin = settings.resolved_vault_dir() / ".obsidian" / "plugins" / "x"
        plugin.mkdir(parents=True)
        r = client.put(
            "/api/vault/file",
            json={"path": ".obsidian/plugins/x/main.js", "content": "alert(1)"},
        )
        assert r.status_code in (400, 415)


def test_restore_trash_requires_dot_trash_prefix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _client(tmp_path, monkeypatch) as client:
        r = client.post(
            "/api/vault/trash/restore",
            json={"trash_key": "_Dashboards", "original_path": "Moved/_Dashboards"},
        )
        assert r.status_code == 400


def test_scoped_sync_without_sources_never_archives() -> None:
    scope = SourceScope(mode="pages", page_url_paths=["acc/reference/http/foo"])
    assert _whole_source(scope) is False
    decision = decide_missing({"a:x": 3}, set(), 9, healthy=True, complete=_whole_source(scope))
    assert not decision.flag and not decision.confirmed and not decision.clear_all


def test_cypher_deny_list_blocks_load_csv() -> None:
    with pytest.raises(ValueError, match="not allowed"):
        neo4j_store.run_cypher_read("LOAD CSV FROM 'file:///etc/passwd' AS row RETURN row")


def test_bad_yaml_frontmatter_does_not_raise(tmp_path: Path) -> None:
    from apiripple.store.db import Store
    from apiripple.vault.regions import merge_with_existing, parse_note
    from apiripple.vault.writer import VaultAction, apply_plan, build_plan

    bad = "---\nmy_alias: [oops\n---\n\n# Body\n"
    parsed = parse_note(bad)
    assert parsed.frontmatter_error is not None

    store = Store(tmp_path / "state.db")
    store.init_schema()
    vault = tmp_path / "vault"
    staging = tmp_path / "staging"
    vault.mkdir()
    staging.mkdir()
    good_rel = "APS/Test/Good.md"
    (vault / "APS" / "Test").mkdir(parents=True)
    (vault / good_rel).write_text(bad, encoding="utf-8")
    store.upsert_vault_manifest(good_rel, page_id="t:good", owner="tool", generated_sha="deadbeef")
    (staging / "APS" / "Test").mkdir(parents=True)
    fm = {"page_id": "t:good", "aps_api": "Test"}
    good_staging, _, _ = merge_with_existing(None, fm, "# Good\n\nsynced")
    (staging / good_rel).write_text(good_staging, encoding="utf-8")

    plan = build_plan(
        staging,
        vault,
        store,
        seen_page_ids={"t:good"},
        discovery_complete=False,
        scope_source_ids=None,
        aps_subdirs=None,
    )
    assert any(i.action in (VaultAction.WRITE, VaultAction.CONFLICT) for i in plan.items)
    stats = apply_plan(plan, staging, vault, store)
    assert stats["writes"] >= 1
    assert "synced" in (vault / good_rel).read_text(encoding="utf-8")


def test_get_file_returns_frontmatter_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _client(tmp_path, monkeypatch) as client:
        vault = get_settings().resolved_vault_dir()
        rel = "Notes/broken.md"
        path = vault / rel
        path.parent.mkdir(parents=True)
        path.write_text("---\nkey: [unclosed\n---\n\n# x\n", encoding="utf-8")
        r = client.get(f"/api/vault/file?path={rel}")
        assert r.status_code == 200
        assert r.json().get("frontmatter_error")
