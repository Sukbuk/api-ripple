from __future__ import annotations

import re
import shutil
from pathlib import Path

from tas_sync.parse.models import PageDocument, PageKind


def _sanitize_segment(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*]', "-", name)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned or "untitled"


def vault_relative_path(doc: PageDocument) -> Path:
    api_folder = _sanitize_segment(doc.api_title or doc.api_name)
    crumbs = [_sanitize_segment(p) for p in doc.breadcrumb if p]
    file_stem = _sanitize_segment(doc.display_name)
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
    folder = _sanitize_segment(api_title)
    path = staging_root / "APS" / folder / f"_{_sanitize_segment(api_slug)}.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def atomic_swap_staging(
    staging_dir: Path,
    vault_dir: Path,
    *,
    success_ratio: float,
    threshold: float,
) -> None:
    if success_ratio < threshold:
        raise RuntimeError(
            f"Success ratio {success_ratio:.2%} below threshold {threshold:.2%}; vault not updated"
        )
    vault_dir.parent.mkdir(parents=True, exist_ok=True)
    backup = vault_dir.parent / f"{vault_dir.name}.bak"
    if backup.exists():
        shutil.rmtree(backup)
    if vault_dir.exists():
        vault_dir.rename(backup)
    try:
        staging_dir.rename(vault_dir)
        from tas_sync.path_safety import ensure_path_owned

        ensure_path_owned(vault_dir)
    except OSError:
        if backup.exists() and not vault_dir.exists():
            backup.rename(vault_dir)
        raise
    if backup.exists():
        shutil.rmtree(backup, ignore_errors=True)


def ensure_dashboard_templates(vault_or_staging: Path) -> None:
    dash = vault_or_staging / "_Dashboards"
    dash.mkdir(parents=True, exist_ok=True)
    meta = vault_or_staging / "_Meta"
    meta.mkdir(parents=True, exist_ok=True)
