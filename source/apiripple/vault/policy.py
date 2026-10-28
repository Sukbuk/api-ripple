from __future__ import annotations

import re
from typing import Any

from apiripple.vault.regions import parse_note

MANAGED_TOP_LEVEL = frozenset({"APS", "_Changes", "_Dashboards", "_Meta", "_Archive"})
MARKDOWN_SUFFIX = {".md", ".markdown"}
WINDOWS_RESERVED = frozenset(
    {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        "COM1",
        "COM2",
        "COM3",
        "COM4",
        "COM5",
        "COM6",
        "COM7",
        "COM8",
        "COM9",
        "LPT1",
        "LPT2",
        "LPT3",
        "LPT4",
        "LPT5",
        "LPT6",
        "LPT7",
        "LPT8",
        "LPT9",
    }
)
_CONTROL_CHARS = re.compile(r"[\x00-\x1f]")


class VaultPolicyError(ValueError):
    """Vault path or ownership policy violation."""


def validate_path_segments(rel: str) -> None:
    """Canonical vault-relative path rules (VAULT-9, VAULT-10)."""
    if not rel:
        return
    parts = [p for p in rel.replace("\\", "/").split("/") if p and p != "."]
    for idx, part in enumerate(parts):
        if part == "..":
            raise VaultPolicyError("Invalid path")
        if part.startswith(".") and not (idx == 0 and part == ".trash"):
            raise VaultPolicyError("Dot-folders are not allowed")
        if ":" in part:
            raise VaultPolicyError("Invalid path segment")
        if part.endswith(".") or part.endswith(" "):
            raise VaultPolicyError("Invalid path segment")
        if _CONTROL_CHARS.search(part):
            raise VaultPolicyError("Invalid path segment")
        base = part.split(".", 1)[0].upper()
        if base in WINDOWS_RESERVED:
            raise VaultPolicyError("Reserved path name")


def require_markdown_path(rel: str) -> None:
    validate_path_segments(rel)
    if not rel.lower().endswith(".md"):
        raise VaultPolicyError("Only markdown notes can be written via the API")


def top_level_folder(rel: str) -> str | None:
    norm = rel.replace("\\", "/").lstrip("/")
    if not norm:
        return None
    return norm.split("/", 1)[0]


def is_managed_path(rel: str) -> bool:
    top = top_level_folder(rel)
    return top in MANAGED_TOP_LEVEL if top else False


def note_owner(manifest: dict[str, Any] | None, existing_text: str | None) -> str:
    if manifest:
        return str(manifest.get("owner") or "user")
    if existing_text:
        parsed = parse_note(existing_text)
        if parsed.has_markers or parsed.frontmatter.get("page_id"):
            return "tool"
    return "user"


def assert_user_owned_path(rel: str, owner: str, *, action: str) -> None:
    if is_managed_path(rel) and action in {"create", "move", "delete", "folder"}:
        raise VaultPolicyError(f"Cannot {action} under managed vault folders")
    if owner == "tool" and action in {"create", "move", "delete"}:
        raise VaultPolicyError("Tool-owned notes cannot be modified this way")


def normalize_note_text(text: str) -> str:
    """LF normalisation on read/write (VAULT-4)."""
    return text.replace("\r\n", "\n").replace("\r", "\n")
