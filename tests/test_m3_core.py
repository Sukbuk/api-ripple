from __future__ import annotations

from pathlib import Path

import pytest

from apiripple.adapters.registry import default_adapter
from apiripple.config import Settings
from apiripple.fetch.policy import FetchPolicyError, validate_fetch_url
from apiripple.init_workspace import run_init
from apiripple.store.db import Store
from apiripple.web.scheduler import APP_STATE_KEY, DEFAULT_WEEKLY_SCHEDULE_CRON
from apiripple.workspace import (
    default_paths,
    ensure_workspace_layout,
    resolved_workspace_root,
    user_workspace_root,
)


def test_fetch_policy_blocks_localhost(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "sources.yaml").write_text(
        "toc_base_url: https://developer.api.autodesk.com\n"
        "page_base_url: https://aps.autodesk.com\n"
        "portal_base_url: https://aps.autodesk.com\n"
        "sources: []\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("TAS_DATA_DIR", str(tmp_path / "data"))
    from apiripple.config import clear_settings_cache, get_settings

    clear_settings_cache()
    settings = get_settings()
    with pytest.raises(FetchPolicyError):
        validate_fetch_url("http://127.0.0.1/secret", settings)


def test_default_adapter_kind() -> None:
    assert default_adapter().kind == "aps_toc"


def test_job_queue_two_queued(tmp_path: Path) -> None:
    store = Store(tmp_path / "state.db")
    store.init_schema()
    a = store.create_job("sync", {})
    store.update_job(a, status="running", started_at="2026-01-01T00:00:00Z")
    b = store.create_job("graph_rebuild", {})
    assert store.next_queued_job()["id"] == b
    assert store.queued_job_count() == 1


def test_init_workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ws = tmp_path / "ws"
    monkeypatch.chdir(tmp_path)
    # run_init exports the workspace paths into os.environ; register them so teardown
    # removes them and they can't outrank other tests' TAS_* settings.
    for name in ("DATA_DIR", "CONFIG_DIR", "VAULT_DIR"):
        for prefix in ("APIRIPPLE_", "TAS_"):
            monkeypatch.setenv(prefix + name, "")
            monkeypatch.delenv(prefix + name)
    code = run_init(ws, json_out=True)
    assert code == 0
    assert (ws / "config" / "settings.yaml").is_file()
    assert (ws / "vault" / ".apiripple-owned").is_file()
    from apiripple.config import clear_settings_cache, get_settings

    clear_settings_cache()
    settings = get_settings()
    paths = default_paths(settings)
    assert paths["config"] == ws / "config"
    assert paths["data"] == ws / "data"
    assert paths["vault"] == ws / "vault"
    store = Store(settings.db_path())
    raw = store.get_app_state(APP_STATE_KEY)
    assert isinstance(raw, dict)
    assert raw.get("enabled") is True
    assert raw.get("cron") == DEFAULT_WEEKLY_SCHEDULE_CRON
    assert raw.get("mode") == "cron"


def test_workspace_root_ignores_vault_dir_parent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """U4: vault_dir alone must not redefine config/data workspace root."""
    vault = tmp_path / "custom-vault"
    vault.mkdir()
    settings = Settings(vault_dir=vault)
    root = resolved_workspace_root(settings)
    assert root != vault.parent
    paths = default_paths(settings)
    assert paths["vault"] == vault
    assert paths["config"] == root / "config"
    assert paths["data"] == root / "data"


def test_workspace_layout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TAS_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("TAS_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("TAS_VAULT_DIR", str(tmp_path / "vault"))
    from apiripple.config import clear_settings_cache, get_settings

    clear_settings_cache()
    paths = ensure_workspace_layout(get_settings())
    assert paths["vault"].is_dir()
    assert user_workspace_root().name  # smoke
