from __future__ import annotations

import re
from pathlib import Path

from apiripple.store.db import Store

WIKILINK_RE = re.compile(r"\[\[([^\]]+)\]\]")


def extract_title(body: str) -> str:
    for line in body.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return ""


def extract_wikilinks(text: str) -> list[str]:
    return [m.group(1).strip() for m in WIKILINK_RE.finditer(text)]


def reindex_vault_all(store: Store, vault_dir: Path) -> int:
    """Rebuild note_index, links, and FTS for every markdown note (M2 repair)."""
    if not vault_dir.is_dir():
        return 0
    count = 0
    for path in vault_dir.rglob("*.md"):
        if path.name.startswith(".") or ".trash" in path.parts:
            continue
        rel = path.relative_to(vault_dir).as_posix()
        index_note_file(store, vault_dir, rel)
        count += 1
    return count


def index_note_file(store: Store, vault_dir: Path, note_path: str) -> None:
    path = vault_dir / note_path
    if not path.is_file():
        return
    text = path.read_text(encoding="utf-8")
    title = extract_title(text)
    mtime = path.stat().st_mtime
    store.upsert_note_index(note_path, title=title, kind="", mtime=mtime)
    store.replace_note_links(note_path, extract_wikilinks(text))
    store.upsert_note_fts(note_path, title, text)
