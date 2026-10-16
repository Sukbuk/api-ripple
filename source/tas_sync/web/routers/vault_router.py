from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from tas_sync.config import get_settings
from tas_sync.store.db import Store
from tas_sync.vault.regions import parse_note
from tas_sync.web.vault_paths import resolve_vault_path, safe_vault_relative

router = APIRouter(prefix="/api/vault", tags=["vault"])

MARKDOWN_SUFFIX = {".md", ".markdown"}
# Cap direct children per tree response so huge SDK folders do not freeze the UI.
TREE_LISTING_LIMIT = 200


def _etag_for_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def _file_meta(store: Store, rel_path: str, path: Path) -> dict[str, Any]:
    manifest = store.get_vault_manifest(rel_path.replace("\\", "/"))
    owner = manifest["owner"] if manifest else "user"
    page_id = manifest.get("page_id") if manifest else None
    kind = "folder" if path.is_dir() else "file"
    if path.is_file() and path.suffix.lower() in MARKDOWN_SUFFIX:
        kind = "note"
    return {
        "id": rel_path or path.name,
        "path": rel_path,
        "label": path.name,
        "kind": kind,
        "owner": owner,
        "page_id": page_id,
    }


@router.get("/tree")
def api_vault_tree(path: str = "", depth: int = 1) -> dict[str, Any]:
    settings = get_settings()
    vault = settings.resolved_vault_dir()
    if not vault.is_dir():
        return {"path": "", "nodes": []}
    rel = safe_vault_relative(path)
    base = resolve_vault_path(vault, rel)
    if not base.is_dir():
        raise HTTPException(status_code=404, detail="Folder not found")
    store = Store(settings.db_path())
    cap_depth = max(1, min(depth, 3))
    nodes: list[dict[str, Any]] = []
    try:
        entries = sorted(base.iterdir(), key=lambda p: p.name.lower())
    except OSError as exc:
        raise HTTPException(status_code=500, detail="Could not read vault directory") from exc
    total_children = len(entries)
    truncated = total_children > TREE_LISTING_LIMIT
    if truncated:
        entries = entries[:TREE_LISTING_LIMIT]
    for entry in entries:
        if entry.name.startswith("."):
            continue
        child_rel = f"{rel}/{entry.name}" if rel else entry.name
        child_rel = child_rel.replace("\\", "/")
        meta = _file_meta(store, child_rel, entry)
        node: dict[str, Any] = {
            **meta,
            "children": None,
        }
        if entry.is_dir() and cap_depth > 1:
            node["children"] = _list_children(store, vault, child_rel, cap_depth - 1)
        nodes.append(node)
    out: dict[str, Any] = {"path": rel, "nodes": nodes}
    if truncated:
        out["truncated"] = True
        out["total"] = total_children
    return out


def _list_children(store: Store, vault: Path, rel: str, depth: int) -> list[dict[str, Any]]:
    base = resolve_vault_path(vault, rel)
    if not base.is_dir():
        return []
    out: list[dict[str, Any]] = []
    for entry in sorted(base.iterdir(), key=lambda p: p.name.lower()):
        if entry.name.startswith("."):
            continue
        child_rel = f"{rel}/{entry.name}".replace("\\", "/")
        meta = _file_meta(store, child_rel, entry)
        node: dict[str, Any] = {**meta, "children": None}
        if entry.is_dir() and depth > 1:
            node["children"] = _list_children(store, vault, child_rel, depth - 1)
        out.append(node)
    return out


@router.get("/file")
def api_vault_file(path: str) -> dict[str, Any]:
    settings = get_settings()
    vault = settings.resolved_vault_dir()
    rel = safe_vault_relative(path)
    if not rel:
        raise HTTPException(status_code=400, detail="path required")
    target = resolve_vault_path(vault, rel)
    if not target.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    raw = target.read_bytes()
    text = raw.decode("utf-8")
    parsed = parse_note(text)
    store = Store(settings.db_path())
    manifest = store.get_vault_manifest(rel)
    owner = manifest["owner"] if manifest else "user"
    page_id = manifest.get("page_id") if manifest else parsed.frontmatter.get("page_id")
    return {
        "path": rel,
        "content": text,
        "etag": _etag_for_bytes(raw),
        "owner": owner,
        "page_id": page_id,
        "frontmatter": parsed.frontmatter,
        "generated": parsed.generated,
        "user_region": parsed.user_region,
        "has_markers": parsed.has_markers,
    }


class VaultFilePut(BaseModel):
    path: str = Field(..., min_length=1, max_length=2048)
    content: str = Field(..., max_length=5_000_000)
    if_match: str | None = None


@router.put("/file")
def api_vault_put_file(
    body: VaultFilePut,
    if_match: str | None = Header(default=None, alias="If-Match"),
) -> dict[str, Any]:
    settings = get_settings()
    vault = settings.resolved_vault_dir()
    rel = safe_vault_relative(body.path)
    target = resolve_vault_path(vault, rel)
    store = Store(settings.db_path())
    manifest = store.get_vault_manifest(rel)
    owner = manifest["owner"] if manifest else "user"
    etag_header = if_match or body.if_match

    if target.is_file():
        existing = target.read_bytes()
        current_etag = _etag_for_bytes(existing)
        if etag_header and etag_header != current_etag:
            raise HTTPException(status_code=409, detail="File changed on disk (etag mismatch)")
        old_text = existing.decode("utf-8")
        if owner == "tool":
            old_parsed = parse_note(old_text)
            new_parsed = parse_note(body.content)
            if old_parsed.has_markers:
                if old_parsed.generated.strip() != new_parsed.generated.strip():
                    raise HTTPException(
                        status_code=422,
                        detail="Generated region is read-only — edit the Notes section below the marker",
                    )
    elif owner == "tool":
        raise HTTPException(status_code=403, detail="Cannot create tool-owned notes via API")

    target.parent.mkdir(parents=True, exist_ok=True)
    encoded = body.content.encode("utf-8")
    target.write_bytes(encoded)
    return {"path": rel, "etag": _etag_for_bytes(encoded), "owner": owner}


@router.get("/search")
def api_vault_search(q: str = "", limit: int = 20) -> dict[str, Any]:
    if not q.strip():
        return {"items": []}
    settings = get_settings()
    store = Store(settings.db_path())
    items = store.search_note_index(q.strip(), limit=limit)
    return {
        "items": [
            {"note_path": row["note_path"], "title": row["title"], "kind": row.get("kind")}
            for row in items
        ],
    }


@router.get("/conflicts")
def api_vault_conflicts(limit: int = 50) -> dict[str, Any]:
    settings = get_settings()
    store = Store(settings.db_path())
    items = store.list_vault_conflicts(limit=limit)
    return {"items": items}
