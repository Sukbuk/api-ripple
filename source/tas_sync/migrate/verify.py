from __future__ import annotations

from pathlib import Path

from tas_sync.store.db import Store
from tas_sync.vault.regions import parse_note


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
