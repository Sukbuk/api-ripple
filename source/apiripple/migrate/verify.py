from __future__ import annotations

import re
from pathlib import Path

from apiripple.store.db import Store
from apiripple.vault.regions import parse_note

_ROOT_LINK = re.compile(r"\]\(/en/docs/")
_RELATIVE_IMG = re.compile(r"!\[[^\]]*\]\((?!https?://|data:)([^)]+)\)")
_DUP_H1 = re.compile(r"^#\s+.+", re.MULTILINE)
_INVALID_TAG = re.compile(r"tags:\s*\n(?:\s*-\s*([^\n]+)\n)+", re.MULTILINE)
_TAG_LINE = re.compile(r"^\s*-\s*(.+)$", re.MULTILINE)
_SAFE_TAG = re.compile(r"^[a-z0-9][a-z0-9/_-]*$")


def vault_note_scan(vault: Path) -> dict[str, int]:
    total = 0
    missing_page_id = 0
    missing_markers = 0
    empty_generated = 0
    for path in vault.rglob("*.md"):
        if path.name.startswith(".") or ".trash" in path.parts:
            continue
        rel = path.relative_to(vault).as_posix()
        if not rel.startswith("APS/"):
            continue
        total += 1
        text = path.read_text(encoding="utf-8", errors="replace")
        parsed = parse_note(text)
        if not parsed.frontmatter.get("page_id"):
            missing_page_id += 1
        if not parsed.has_markers:
            missing_markers += 1
        body = parsed.generated.strip() if parsed.has_markers else parsed.generated.strip()
        if len(body) < 40:
            empty_generated += 1
    return {
        "aps_notes": total,
        "missing_page_id": missing_page_id,
        "missing_markers": missing_markers,
        "empty_generated": empty_generated,
    }


def vault_quality_scan(vault: Path) -> dict[str, int]:
    """Markdown quality gates for M2 rehearsal / CI (PIPE-6)."""
    root_relative_links = 0
    relative_images = 0
    duplicate_h1 = 0
    invalid_tags = 0
    notes = 0
    for path in vault.rglob("*.md"):
        if path.name.startswith(".") or ".trash" in path.parts:
            continue
        rel = path.relative_to(vault).as_posix()
        if not rel.startswith("APS/"):
            continue
        notes += 1
        text = path.read_text(encoding="utf-8", errors="replace")
        root_relative_links += len(_ROOT_LINK.findall(text))
        for match in _RELATIVE_IMG.finditer(text):
            src = match.group(1).strip()
            if not src.startswith(("http://", "https://", "data:")):
                relative_images += 1
        headings = _DUP_H1.findall(text)
        if len(headings) > 1:
            duplicate_h1 += 1
        fm_block = _INVALID_TAG.search(text)
        if fm_block:
            for tag in _TAG_LINE.findall(fm_block.group(0)):
                t = tag.strip().lower()
                if t and not _SAFE_TAG.match(t):
                    invalid_tags += 1
    return {
        "aps_notes": notes,
        "root_relative_links": root_relative_links,
        "relative_images": relative_images,
        "duplicate_h1_notes": duplicate_h1,
        "invalid_tags": invalid_tags,
    }


def repair_metrics(store: Store, vault: Path) -> dict[str, int | float]:
    scan = vault_note_scan(vault) if vault.is_dir() else {}
    with store.connect() as conn:
        manifest = int(conn.execute("SELECT COUNT(*) AS n FROM vault_manifest").fetchone()["n"])
        note_index = int(conn.execute("SELECT COUNT(*) AS n FROM note_index").fetchone()["n"])
        registry = int(conn.execute("SELECT COUNT(*) AS n FROM page_registry").fetchone()["n"])
        links = int(conn.execute("SELECT COUNT(*) AS n FROM note_links").fetchone()["n"])
    aps = int(scan.get("aps_notes", 0))
    empty = int(scan.get("empty_generated", 0))
    empty_pct = (100.0 * empty / aps) if aps else 0.0
    return {
        **scan,
        "vault_manifest": manifest,
        "note_index": note_index,
        "page_registry": registry,
        "note_links": links,
        "empty_body_pct": round(empty_pct, 2),
    }
