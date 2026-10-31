"""Packaged default config and vault templates (distribution / frozen builds)."""

from __future__ import annotations

from importlib import resources
from pathlib import Path


def _defaults_root() -> resources.abc.Traversable:
    return resources.files(__package__)


def read_text(relative: str) -> str:
    """Read a UTF-8 file from ``apiripple.defaults``."""
    return (_defaults_root() / relative).read_text(encoding="utf-8")


def read_bytes(relative: str) -> bytes:
    return (_defaults_root() / relative).read_bytes()


def iter_vault_template_md() -> list[tuple[str, str]]:
    """Return ``(vault-relative path, text)`` for shipped dashboard/meta templates."""
    out: list[tuple[str, str]] = []
    root = _defaults_root() / "vault-templates"
    for folder in ("_Dashboards", "_Meta"):
        base = root / folder
        if not base.is_dir():
            continue
        for item in sorted(base.iterdir()):
            if item.name.endswith(".md"):
                rel = f"{folder}/{item.name}"
                out.append((rel, item.read_text(encoding="utf-8")))
    return out


def copy_default_config_file(name: str, dest: Path) -> None:
    """Copy ``config/<name>`` from package data to ``dest`` if the packaged file exists."""
    src = _defaults_root() / "config" / name
    if src.is_file():
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
