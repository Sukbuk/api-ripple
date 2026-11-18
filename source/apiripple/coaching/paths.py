from __future__ import annotations

from pathlib import Path

from apiripple.config import Settings


def coaching_data_root(settings: Settings) -> Path:
    return settings.resolved_data_dir() / "coaching"


def templates_root(settings: Settings) -> Path:
    return coaching_data_root(settings) / "templates"


def template_dir(settings: Settings, profile_id: int) -> Path:
    return templates_root(settings) / str(profile_id)


def template_file_path(settings: Settings, profile_id: int, *, rel: str) -> Path:
    base = template_dir(settings, profile_id).resolve()
    target = (base / rel).resolve()
    if base not in target.parents and target != base:
        raise ValueError("Invalid template storage path")
    return target