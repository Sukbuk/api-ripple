from __future__ import annotations

from pathlib import Path, PurePosixPath

from apiripple.store.db import Store, escape_like
from apiripple.web.vault_paths import resolve_vault_path, safe_vault_relative


def _normalize_link(link: str) -> str:
    return link.strip().replace("\\", "/")


def _path_variants(link: str) -> list[str]:
    base = _normalize_link(link)
    if not base:
        return []
    variants = [base]
    if not base.lower().endswith(".md"):
        variants.append(f"{base}.md")
    if not base.lower().endswith(".markdown"):
        variants.append(f"{base}.markdown")
    return list(dict.fromkeys(variants))


def resolve_wikilink(
    store: Store,
    vault: Path,
    link: str,
    *,
    from_note: str | None = None,
) -> str | None:
    """Map wikilink label/path to a vault note_path, or None if unresolved."""
    variants = _path_variants(link)
    if not variants:
        return None

    with store.connect() as conn:
        for candidate in variants:
            row = conn.execute(
                "SELECT note_path FROM note_index WHERE note_path = ?",
                (candidate,),
            ).fetchone()
            if row:
                return str(row["note_path"])

        title_key = _normalize_link(link)
        row = conn.execute(
            "SELECT note_path FROM note_index WHERE lower(title) = lower(?) ORDER BY note_path LIMIT 1",  # noqa: E501
            (title_key,),
        ).fetchone()
        if row:
            return str(row["note_path"])

        basename = PurePosixPath(title_key).name
        if basename and basename != title_key:
            escaped = escape_like(basename)
            row = conn.execute(
                """
                SELECT note_path FROM note_index
                WHERE note_path LIKE ? ESCAPE '\\' OR note_path LIKE ? ESCAPE '\\'
                ORDER BY note_path
                LIMIT 1
                """,
                (f"%/{escaped}", f"%/{escaped}.md"),
            ).fetchone()
            if row:
                return str(row["note_path"])

    if from_note:
        parent = PurePosixPath(from_note.replace("\\", "/")).parent
        for candidate in variants:
            rel = str(parent / candidate) if str(parent) != "." else candidate
            rel = rel.replace("\\", "/")
            try:
                safe_vault_relative(rel)
                if resolve_vault_path(vault, rel).is_file():
                    return rel
            except (ValueError, OSError):
                continue

    for candidate in variants:
        try:
            safe_vault_relative(candidate)
            if resolve_vault_path(vault, candidate).is_file():
                return candidate.replace("\\", "/")
        except (ValueError, OSError):
            continue
    return None


def backlink_source_candidates(note_path: str, title: str | None) -> list[str]:
    rel = note_path.replace("\\", "/")
    p = PurePosixPath(rel)
    candidates = {rel, p.name, p.stem}
    if title:
        candidates.add(title.strip())
    return [c for c in candidates if c]
