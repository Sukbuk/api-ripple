"""Validation for the CMS-push settings.

These are deliberately not ``*_dir`` and not in ``path_safety.PATH_FIELDS``: that validator
accepts only
a missing, empty, or tool-owned directory, which an existing Node repo can never be. These point at
*foreign* repos, so the rules are the opposite: the directory must exist and already look like
the repo we expect. An empty value means "not configured" and is always allowed, so a field
can be cleared.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

CMS_SETTING_FIELDS = ("hydration_repo_path", "cms_repo_path", "node_path")


def _check_hydration_repo(value: str) -> None:
    root = Path(value)
    if not root.is_dir():
        raise ValueError(f"hydration_repo_path is not a directory: {value}")
    if not (root / "src" / "cli.mjs").is_file():
        raise ValueError(
            "hydration_repo_path does not look like an aps-hydration checkout "
            "(no src/cli.mjs). Point it at that repo's root."
        )


def _check_cms_repo(value: str) -> None:
    root = Path(value)
    if not root.is_dir():
        raise ValueError(f"cms_repo_path is not a directory: {value}")
    missing = [sub for sub in ("content/apis", "data/generated") if not (root / sub).is_dir()]
    if missing:
        raise ValueError(
            "cms_repo_path does not look like the aps-platform-solutions checkout "
            f"(missing {', '.join(missing)})."
        )


def _check_node(value: str) -> None:
    if not Path(value).is_file():
        raise ValueError(f"node_path is not an executable file: {value}")


_CHECKS = {
    "hydration_repo_path": _check_hydration_repo,
    "cms_repo_path": _check_cms_repo,
    "node_path": _check_node,
}


def validate_cms_settings(updates: dict[str, Any]) -> None:
    """Validate any CMS-push path settings present in ``updates``. Empty values are skipped.

    Raises ValueError with a human-readable message on the first invalid field.
    """
    for field, check in _CHECKS.items():
        if field not in updates:
            continue
        value = updates[field]
        if value in (None, ""):
            continue
        check(str(value))
