from __future__ import annotations

import re
import shutil
import time
from pathlib import Path

from apiripple.vault.indexer import index_note_file
from apiripple.web.vault_paths import resolve_vault_path, safe_vault_relative

MARKDOWN_SUFFIX = {".md", ".markdown"}
INVALID_NAME = re.compile(r'[<>:"/\\|?*\x00]')
WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]+)?(?:\|[^\]]+)?\]\]")


class VaultFsError(ValueError):
    pass


def _ensure_md_name(name: str) -> str:
    base = name.strip()
    if not base:
        raise VaultFsError("Name is required")
    if INVALID_NAME.search(base):
        raise VaultFsError("Name contains invalid characters")
    if base.startswith("."):
        raise VaultFsError("Hidden names are not allowed")
    if not base.lower().endswith(".md"):
        base = f"{base}.md"
    return base


def create_note(vault: Path, rel_dir: str, name: str, content: str) -> str:
    rel_parent = safe_vault_relative(rel_dir)
    filename = _ensure_md_name(name)
    rel = f"{rel_parent}/{filename}" if rel_parent else filename
    rel = rel.replace("\\", "/")
    target = resolve_vault_path(vault, rel)
    if target.exists():
        raise VaultFsError("A file with that name already exists")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return rel


def create_folder(vault: Path, rel_parent: str, name: str) -> str:
    parent = safe_vault_relative(rel_parent)
    folder_name = name.strip()
    if not folder_name or INVALID_NAME.search(folder_name) or folder_name.startswith("."):
        raise VaultFsError("Invalid folder name")
    rel = f"{parent}/{folder_name}" if parent else folder_name
    rel = rel.replace("\\", "/")
    target = resolve_vault_path(vault, rel)
    if target.exists():
        raise VaultFsError("Folder already exists")
    target.mkdir(parents=True, exist_ok=False)
    return rel


def move_path(vault: Path, from_rel: str, to_rel: str) -> str:
    src = safe_vault_relative(from_rel)
    dst = safe_vault_relative(to_rel)
    if not src or not dst:
        raise VaultFsError("path required")
    src_path = resolve_vault_path(vault, src)
    dst_path = resolve_vault_path(vault, dst)
    if not src_path.exists():
        raise VaultFsError("Source not found")
    if dst_path.exists():
        raise VaultFsError("Destination already exists")
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src_path), str(dst_path))
    return dst


def trash_path(vault: Path, rel: str) -> tuple[str, str]:
    """Move rel into vault/.trash/<ts>/…; return (trash_key, original_rel)."""
    src_rel = safe_vault_relative(rel)
    if not src_rel:
        raise VaultFsError("path required")
    if src_rel.startswith(".trash/"):
        raise VaultFsError("Already in trash")
    src = resolve_vault_path(vault, src_rel)
    if not src.exists():
        raise VaultFsError("Not found")
    ts = str(int(time.time() * 1000))
    trash_root = vault / ".trash" / ts
    trash_root.mkdir(parents=True, exist_ok=True)
    dest = trash_root / src_rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dest))
    return f".trash/{ts}/{src_rel}", src_rel


def restore_trash(vault: Path, trash_key: str, original_rel: str) -> str:
    key = safe_vault_relative(trash_key)
    if not key.startswith(".trash/"):
        raise VaultFsError("trash_key must be under .trash/")
    orig = safe_vault_relative(original_rel)
    trash_file = resolve_vault_path(vault, key)
    if not trash_file.exists():
        raise VaultFsError("Trash entry not found")
    dest = resolve_vault_path(vault, orig)
    if dest.exists():
        raise VaultFsError("Original path is occupied")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(trash_file), str(dest))
    trash_dir = trash_file.parent
    if trash_dir.is_dir() and not any(trash_dir.iterdir()):
        shutil.rmtree(trash_dir, ignore_errors=True)
    return orig


def rewrite_wikilinks(vault: Path, old_rel: str, new_rel: str) -> list[str]:
    """Rewrite [[wikilinks]] pointing at old_rel; return list of modified note paths."""
    old = safe_vault_relative(old_rel)
    new = safe_vault_relative(new_rel)
    old_stem = Path(old).stem
    new_link = new
    changed: list[str] = []
    for path in vault.rglob("*.md"):
        if path.name.startswith(".") or ".trash" in path.parts:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        rel = path.relative_to(vault).as_posix()

        def repl(match: re.Match[str]) -> str:
            target = match.group(1).strip()
            if target == old or target == old_stem or target.endswith(old):
                return f"[[{new_link}]]"
            return match.group(0)

        updated = WIKILINK_RE.sub(repl, text)
        if updated != text:
            path.write_text(updated, encoding="utf-8")
            changed.append(rel)
    return changed


def reindex_note(store, vault: Path, rel: str) -> None:
    if Path(rel).suffix.lower() in MARKDOWN_SUFFIX:
        index_note_file(store, vault, rel)
