from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from apiripple.config import Settings, clear_settings_cache
from apiripple.path_safety import PATH_MARKER
from tests.golden.harness import load_manifest


def mark_owned(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    (path / PATH_MARKER).write_text("test", encoding="utf-8")


def corpus_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    manifest = load_manifest()
    cfg = tmp_path / "config"
    data = tmp_path / "data"
    vault = data / "vault"
    staging = data / "staging"
    mark_owned(data)
    mark_owned(vault)
    mark_owned(staging)
    cfg.mkdir()

    sources = [
        {"id": s["id"], "title": s["title"], "enabled": True} for s in manifest["sources"]
    ]
    (cfg / "sources.yaml").write_text(
        yaml.safe_dump(
            {
                "toc_base_url": manifest["cdn_base"],
                "page_base_url": manifest["cdn_base"],
                "portal_base_url": "https://aps.autodesk.com/en/docs",
                "sources": sources,
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    clear_settings_cache()
    settings = Settings(
        config_dir=cfg,
        data_dir=data,
        vault_dir=vault,
        staging_dir=staging,
        graph_rebuild_after_run=False,
        max_concurrency=4,
        requests_per_second=200.0,
        max_retries=0,
    )
    monkeypatch.setattr("apiripple.config.get_settings", lambda: settings)
    return settings
