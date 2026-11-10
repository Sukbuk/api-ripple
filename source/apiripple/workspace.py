from __future__ import annotations

import shutil
from pathlib import Path

from apiripple.brand import APP_SLUG, LEGACY_OWNED_MARKER, OWNED_MARKER
from apiripple.config import Settings


def user_workspace_root() -> Path:
    """Default workspace when APIRIPPLE_* path env vars are unset (PLAT-11).

    The legacy workspace directory stays in use until ``apiripple workspace
    migrate --apply`` moves it (BR-9).
    """
    from apiripple import workspace_migrate

    if workspace_migrate.pending():
        return workspace_migrate.legacy_root()
    return workspace_migrate.new_root()


def resolved_workspace_root(settings: Settings) -> Path:
    if settings.data_dir is not None:
        return settings.data_dir.parent
    if settings.config_dir is not None:
        return settings.config_dir.parent
    if settings.vault_dir is not None:
        return settings.vault_dir.parent
    return user_workspace_root()


def default_paths(settings: Settings) -> dict[str, Path]:
    root = resolved_workspace_root(settings)
    return {
        "config": settings.config_dir or (root / "config"),
        "data": settings.data_dir or (root / "data"),
        "vault": settings.vault_dir or (root / "vault"),
        "staging": settings.staging_dir or (root / "data" / "staging"),
    }


def ensure_workspace_layout(settings: Settings) -> dict[str, Path]:
    paths = default_paths(settings)
    for key in ("config", "data", "vault", "staging"):
        paths[key].mkdir(parents=True, exist_ok=True)
    marker = paths["vault"] / OWNED_MARKER
    if not marker.is_file() and not (paths["vault"] / LEGACY_OWNED_MARKER).is_file():
        marker.write_text(f"{APP_SLUG} workspace\n", encoding="utf-8")
    return paths


def seed_config_templates(config_dir: Path, repo_root: Path | None = None) -> None:
    """Copy packaged defaults when missing (OPS-5)."""
    from apiripple import defaults as packaged_defaults
    from apiripple.config import is_dev_checkout

    config_dir.mkdir(parents=True, exist_ok=True)
    settings_dst = config_dir / "settings.yaml"
    if not settings_dst.is_file():
        example = None
        if repo_root is not None:
            candidate = repo_root / "config" / "settings.example.yaml"
            if candidate.is_file():
                example = candidate
        if example is None and is_dev_checkout() and repo_root is None:
            from apiripple.config import _repo_root

            candidate = _repo_root() / "config" / "settings.example.yaml"
            if candidate.is_file():
                example = candidate
        if example is not None:
            shutil.copy2(example, settings_dst)
        else:
            try:
                packaged_defaults.copy_default_config_file("settings.example.yaml", settings_dst)
            except OSError:
                settings_dst.write_text('ui_bind_host: "127.0.0.1"\n', encoding="utf-8")
    sources_dst = config_dir / "sources.yaml"
    if not sources_dst.is_file():
        packaged_path = None
        if repo_root is not None:
            candidate = repo_root / "config" / "sources.yaml"
            if candidate.is_file():
                packaged_path = candidate
        if packaged_path is None and is_dev_checkout() and repo_root is None:
            from apiripple.config import _repo_root

            candidate = _repo_root() / "config" / "sources.yaml"
            if candidate.is_file():
                packaged_path = candidate
        if packaged_path is not None:
            shutil.copy2(packaged_path, sources_dst)
        else:
            try:
                packaged_defaults.copy_default_config_file("sources.yaml", sources_dst)
            except OSError:
                sources_dst.write_text(
                    "toc_base_url: https://developer.doc.config.autodesk.com/bPlouYTd\n"
                    "page_base_url: https://developer.doc.autodesk.com/bPlouYTd\n"
                    "portal_base_url: https://aps.autodesk.com/en/docs\n"
                    "sources: []\n",
                    encoding="utf-8",
                )
