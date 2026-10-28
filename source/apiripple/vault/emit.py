from __future__ import annotations

import re
import shutil
from pathlib import Path
from typing import TYPE_CHECKING

from apiripple.parse.models import PageDocument, PageKind

if TYPE_CHECKING:
    from apiripple.store.db import Store
    from apiripple.vault.writer import VaultPlan

# Tool-owned vault subtrees; user notes and `.obsidian/` at vault root are preserved (B-M8).
MANAGED_VAULT_TOPLEVEL = ("APS", "_Changes", "_Dashboards", "_Meta")


def _sanitize_segment(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]', "-", name)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = cleaned.replace("..", "")
    return cleaned or "untitled"


def _safe_path_parts(parts: list[str]) -> list[str]:
    out: list[str] = []
    for p in parts:
        seg = _sanitize_segment(p)
        if seg in (".", "..", ""):
            continue
        out.append(seg)
    return out


def vault_relative_path(doc: PageDocument) -> Path:
    api_folder = _sanitize_segment(doc.api_title or doc.api_name or "api")
    crumbs = _safe_path_parts(list(doc.breadcrumb))
    file_stem = _sanitize_segment(doc.display_name or "untitled")
    if not crumbs:
        return Path("APS") / api_folder / f"{file_stem}.md"
    if doc.kind == PageKind.CHANGELOG and not any("Change History" in c for c in crumbs):
        return Path("APS") / api_folder / "Change History" / f"{file_stem}.md"
    if len(crumbs) == 1:
        return Path("APS") / api_folder / f"{file_stem}.md"
    subdirs = crumbs[:-1]
    return Path("APS") / api_folder / Path(*subdirs) / f"{file_stem}.md"


def note_path(staging_root: Path, doc: PageDocument) -> Path:
    return staging_root / vault_relative_path(doc)


def write_note(staging_root: Path, doc: PageDocument, content: str) -> Path:
    path = note_path(staging_root, doc)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def write_moc(staging_root: Path, api_title: str, api_slug: str, content: str) -> Path:
    folder = _sanitize_segment(api_title or "api")
    path = staging_root / "APS" / folder / f"_{_sanitize_segment(api_slug)}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _merge_tree_files(src_root: Path, dest_root: Path) -> None:
    """Copy files from src into dest, preserving existing siblings (append-only merge)."""
    dest_root.mkdir(parents=True, exist_ok=True)
    for path in src_root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(src_root)
        dest = dest_root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)


def merge_managed_vault(
    staging_dir: Path,
    vault_dir: Path,
    *,
    aps_subdirs: set[str] | None = None,
) -> None:
    """Copy tool-managed folders into the vault without touching user-owned root files.

    When ``aps_subdirs`` is set (scoped sync), only those top-level folders under ``APS/``
    are replaced; other API trees are left intact. ``_Changes`` is always merged
    file-by-file so prior digests are never deleted.
    """
    vault_dir.mkdir(parents=True, exist_ok=True)
    for name in MANAGED_VAULT_TOPLEVEL:
        src = staging_dir / name
        if not src.is_dir():
            continue
        dest = vault_dir / name
        if name == "_Changes":
            _merge_tree_files(src, dest)
            continue
        if name == "APS":
            if aps_subdirs:
                dest.mkdir(parents=True, exist_ok=True)
                for sub in aps_subdirs:
                    src_sub = src / sub
                    if not src_sub.is_dir():
                        continue
                    dest_sub = dest / sub
                    if dest_sub.exists():
                        shutil.rmtree(dest_sub)
                    shutil.copytree(src_sub, dest_sub)
                continue
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(src, dest)


def atomic_swap_staging(
    staging_dir: Path,
    vault_dir: Path,
    *,
    success_ratio: float,
    threshold: float,
    aps_subdirs: set[str] | None = None,
    store: "Store | None" = None,
    run_id: int | None = None,
    seen_page_ids: set[str] | None = None,
    discovery_complete: bool = False,
    scope_source_ids: set[str] | None = None,
    plan_only: bool = False,
) -> "VaultPlan | None":
    from apiripple.vault.writer import VaultPlan, apply_staging_to_vault

    if success_ratio < threshold:
        raise RuntimeError(
            f"Success ratio {success_ratio:.2%} below threshold {threshold:.2%}; vault not updated"
        )
    if store is not None:
        plan = apply_staging_to_vault(
            staging_dir,
            vault_dir,
            store,
            seen_page_ids=seen_page_ids or set(),
            discovery_complete=discovery_complete,
            scope_source_ids=scope_source_ids,
            aps_subdirs=aps_subdirs,
            run_id=run_id,
            plan_only=plan_only,
        )
        if plan_only:
            return plan
    else:
        merge_managed_vault(staging_dir, vault_dir, aps_subdirs=aps_subdirs)
        plan = None
    from apiripple.path_safety import ensure_path_owned

    ensure_path_owned(vault_dir)
    if not plan_only:
        shutil.rmtree(staging_dir, ignore_errors=True)
    return plan


def ensure_dashboard_templates(vault_or_staging: Path) -> None:
    dash = vault_or_staging / "_Dashboards"
    dash.mkdir(parents=True, exist_ok=True)
    meta = vault_or_staging / "_Meta"
    meta.mkdir(parents=True, exist_ok=True)
