from __future__ import annotations

import json
from pathlib import Path

from apiripple.config import Settings, clear_settings_cache, get_settings
from apiripple.store.db import Store
from apiripple.workspace import ensure_workspace_layout, seed_config_templates


def run_init(
    workspace: Path | None = None,
    *,
    vault_path: Path | None = None,
    json_out: bool = False,
) -> int:
    if workspace is not None:
        import os

        os.environ.setdefault("TAS_DATA_DIR", str(workspace / "data"))
        os.environ.setdefault("TAS_CONFIG_DIR", str(workspace / "config"))
        if vault_path:
            os.environ.setdefault("TAS_VAULT_DIR", str(vault_path))
        elif workspace:
            os.environ.setdefault("TAS_VAULT_DIR", str(workspace / "vault"))
        clear_settings_cache()
    settings = get_settings()
    paths = ensure_workspace_layout(settings)
    seed_config_templates(paths["config"], settings.repo_root)
    store = Store(settings.db_path())
    store.init_schema()
    payload = {
        "workspace": str(paths["data"].parent),
        "config_dir": str(paths["config"]),
        "data_dir": str(paths["data"]),
        "vault_dir": str(paths["vault"]),
        "db": str(settings.db_path()),
    }
    if json_out:
        print(json.dumps(payload, indent=2))
    else:
        print("Workspace ready:")
        for k, v in payload.items():
            print(f"  {k}: {v}")
    return 0
