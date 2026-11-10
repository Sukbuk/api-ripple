from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from apiripple.parse.models import PageDocument, PageKind

# Tool-owned vault subtrees; user notes and `.obsidian/` at vault root are preserved (B-M8).
MANAGED_VAULT_TOPLEVEL = ("APS", "_Changes", "_Dashboards", "_Meta")

# Run outputs that belong to no single source; the sink writes them file by file.
SHARED_VAULT_TOPLEVEL = ("_Changes", "_Dashboards", "_Meta")


@dataclass(frozen=True)
class NoteFolder:
    """Where a source's notes live: ``<domain folder>/<source subfolder>`` (from the registry)."""

    domain_folder: str
    subfolder: str

    @property
    def root(self) -> str:
        return f"{self.domain_folder}/{self.subfolder}"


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


def vault_relative_path(doc: PageDocument, folder: NoteFolder | None = None) -> Path:
    """Vault-relative note path. With a ``folder`` the registry decides the top two segments;
    without one the legacy ``APS/<api_title>`` derivation applies (reparse, old callers)."""
    if folder is not None:
        base = Path(folder.domain_folder) / folder.subfolder
    else:
        base = Path("APS") / _sanitize_segment(doc.api_title or doc.api_name or "api")
    crumbs = _safe_path_parts(list(doc.breadcrumb))
    file_stem = _sanitize_segment(doc.display_name or "untitled")
    if not crumbs:
        return base / f"{file_stem}.md"
    if doc.kind == PageKind.CHANGELOG and not any("Change History" in c for c in crumbs):
        return base / "Change History" / f"{file_stem}.md"
    if len(crumbs) == 1:
        return base / f"{file_stem}.md"
    return base / Path(*crumbs[:-1]) / f"{file_stem}.md"


def moc_relative_path(api_slug: str, folder: NoteFolder) -> str:
    return f"{folder.root}/_{_sanitize_segment(api_slug)}.md"


def shared_template_files(repo_root: Path | None = None) -> dict[str, str]:
    """Dashboard and meta templates shipped with the app, as ``rel path -> text``."""
    from apiripple import defaults as packaged_defaults
    from apiripple.config import _repo_root, is_dev_checkout

    out: dict[str, str] = {}
    root = repo_root if repo_root is not None else (_repo_root() if is_dev_checkout() else None)
    if root is not None:
        for name in ("_Dashboards", "_Meta"):
            src = root / "vault-templates" / name
            if not src.is_dir():
                continue
            for item in sorted(src.glob("*.md")):
                out[f"{name}/{item.name}"] = item.read_text(encoding="utf-8")
    if out:
        return out
    return dict(packaged_defaults.iter_vault_template_md())
