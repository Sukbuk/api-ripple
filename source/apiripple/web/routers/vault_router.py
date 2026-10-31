from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from apiripple.config import get_settings
from apiripple.store.db import Store
from apiripple.vault.fs_ops import (
    VaultFsError,
    create_folder,
    create_note,
    move_path,
    reindex_note,
    restore_trash,
    rewrite_wikilinks,
    trash_path,
)
from apiripple.vault.indexer import extract_wikilinks
from apiripple.vault.policy import (
    VaultPolicyError,
    assert_user_owned_path,
    normalize_note_text,
    note_owner,
    require_markdown_path,
)
from apiripple.vault.regions import generated_char_range, parse_note
from apiripple.vault.wikilink_resolve import backlink_source_candidates, resolve_wikilink
from apiripple.web.schemas import VaultConflictList, VaultFile, VaultTreeResponse
from apiripple.web.vault_paths import resolve_vault_path, safe_vault_relative

router = APIRouter(prefix="/api/vault", tags=["vault"])

MARKDOWN_SUFFIX = {".md", ".markdown"}
TREE_LISTING_DEFAULT = 200
TREE_LISTING_MAX = 500
VAULT_FILE_MAX_BYTES = 2 * 1024 * 1024


def _etag_for_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def _child_rel(rel: str, entry: Path) -> str:
    child = f"{rel}/{entry.name}" if rel else entry.name
    return child.replace("\\", "/")


def _sort_entries(entries: list[Path]) -> list[Path]:
    return sorted(entries, key=lambda p: (not p.is_dir(), p.name.lower()))


def _file_meta(
    manifest: dict[str, Any] | None,
    rel_path: str,
    path: Path,
) -> dict[str, Any]:
    owner = manifest["owner"] if manifest else "user"
    page_id = manifest.get("page_id") if manifest else None
    kind = "folder" if path.is_dir() else "file"
    openable = False
    size: int | None = None
    if path.is_file():
        try:
            size = path.stat().st_size
        except OSError:
            size = None
        if path.suffix.lower() in MARKDOWN_SUFFIX:
            kind = "note"
            openable = True
    return {
        "id": rel_path or path.name,
        "path": rel_path,
        "label": path.name,
        "kind": kind,
        "owner": owner,
        "page_id": page_id,
        "openable": openable,
        "size": size,
    }


@router.get("/tree", response_model=VaultTreeResponse)
def api_vault_tree(
    path: str = "",
    depth: int = 1,
    offset: int = 0,
    limit: int = TREE_LISTING_DEFAULT,
) -> dict[str, Any]:
    settings = get_settings()
    vault = settings.resolved_vault_dir()
    if not vault.is_dir():
        return {"path": "", "nodes": [], "total": 0, "next_offset": None}
    rel = safe_vault_relative(path)
    base = resolve_vault_path(vault, rel)
    if not base.is_dir():
        raise HTTPException(status_code=404, detail="Folder not found")
    store = Store(settings.db_path())
    page_limit = max(1, min(limit, TREE_LISTING_MAX))
    page_offset = max(0, offset)
    try:
        raw_entries = list(base.iterdir())
    except OSError as exc:
        raise HTTPException(status_code=500, detail="Could not read vault directory") from exc
    visible = [e for e in _sort_entries(raw_entries) if not e.name.startswith(".")]
    total = len(visible)
    page_entries = visible[page_offset : page_offset + page_limit]
    rel_paths = [_child_rel(rel, entry) for entry in page_entries]
    manifests = store.get_vault_manifest_many(rel_paths)
    nodes: list[dict[str, Any]] = []
    for entry, child_rel in zip(page_entries, rel_paths, strict=True):
        meta = _file_meta(manifests.get(child_rel), child_rel, entry)
        nodes.append({**meta, "children": None})
    next_offset: int | None = None
    if page_offset + len(page_entries) < total:
        next_offset = page_offset + len(page_entries)
    out: dict[str, Any] = {
        "path": rel,
        "nodes": nodes,
        "total": total,
        "next_offset": next_offset,
    }
    # depth>1 is ignored — clients lazy-load one level at a time.
    if depth != 1:
        out["depth_ignored"] = True
    return out


@router.get("/file", response_model=VaultFile)
def api_vault_file(path: str) -> dict[str, Any]:
    settings = get_settings()
    vault = settings.resolved_vault_dir()
    rel = safe_vault_relative(path)
    if not rel:
        raise HTTPException(status_code=400, detail="path required")
    target = resolve_vault_path(vault, rel)
    if not target.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    if target.suffix.lower() not in MARKDOWN_SUFFIX:
        raise HTTPException(
            status_code=415,
            detail="Only markdown notes can be opened in the vault editor",
        )
    raw = target.read_bytes()
    if len(raw) > VAULT_FILE_MAX_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds {VAULT_FILE_MAX_BYTES // (1024 * 1024)} MB editor limit",
        )
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=415, detail="File is not valid UTF-8 text") from exc
    parsed = parse_note(text)
    store = Store(settings.db_path())
    manifest = store.get_vault_manifest(rel)
    owner = manifest["owner"] if manifest else "user"
    page_id = manifest.get("page_id") if manifest else parsed.frontmatter.get("page_id")
    index_row = store.get_note_index_row(rel)
    title = index_row["title"] if index_row else None
    candidates = backlink_source_candidates(rel, title)
    backlinks = store.list_backlink_sources(rel, candidates)
    raw_links = extract_wikilinks(text)
    links = [
        {
            "raw": raw,
            "path": resolve_wikilink(store, vault, raw, from_note=rel),
        }
        for raw in raw_links
    ]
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
        "frontmatter_error": parsed.frontmatter_error,
        "links": links,
        "backlinks": backlinks,
        "backlinks_count": len(backlinks),
        "generated_range": generated_char_range(text),
    }


@router.get("/resolve")
def api_vault_resolve(link: str, from_path: str = "") -> dict[str, Any]:
    settings = get_settings()
    vault = settings.resolved_vault_dir()
    store = Store(settings.db_path())
    from_note = safe_vault_relative(from_path) if from_path.strip() else None
    resolved = resolve_wikilink(store, vault, link, from_note=from_note)
    return {"link": link, "path": resolved, "resolved": resolved is not None}


@router.get("/backlinks")
def api_vault_backlinks(path: str, limit: int = 100) -> dict[str, Any]:
    settings = get_settings()
    store = Store(settings.db_path())
    rel = safe_vault_relative(path)
    if not rel:
        raise HTTPException(status_code=400, detail="path required")
    index_row = store.get_note_index_row(rel)
    title = index_row["title"] if index_row else None
    candidates = backlink_source_candidates(rel, title)
    items = store.list_backlink_sources(rel, candidates, limit=limit)
    return {"path": rel, "items": items}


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
    try:
        require_markdown_path(rel)
    except VaultPolicyError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    target = resolve_vault_path(vault, rel)
    store = Store(settings.db_path())
    manifest = store.get_vault_manifest(rel)
    etag_header = if_match or body.if_match
    old_text: str | None = None
    if target.is_file():
        try:
            existing = target.read_bytes()
        except OSError as exc:
            raise HTTPException(status_code=500, detail="Could not read file") from exc
        current_etag = _etag_for_bytes(existing)
        try:
            old_text = normalize_note_text(existing.decode("utf-8"))
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=415, detail="File is not valid UTF-8") from exc
    owner = note_owner(manifest, old_text)
    content = normalize_note_text(body.content)

    if target.is_file():
        if etag_header and etag_header != current_etag:
            raise HTTPException(
                status_code=409,
                detail={
                    "message": "File changed on disk (etag mismatch)",
                    "current_etag": current_etag,
                    "current_content": old_text[:50_000],
                },
            )
        if owner == "tool":
            old_parsed = parse_note(old_text)
            new_parsed = parse_note(content)
            if old_parsed.has_markers:
                if old_parsed.generated.strip() != new_parsed.generated.strip():
                    raise HTTPException(
                        status_code=422,
                        detail="Generated region is read-only — edit the Notes section below the marker",  # noqa: E501
                    )
    elif owner == "tool":
        raise HTTPException(status_code=403, detail="Cannot create tool-owned notes via API")

    target.parent.mkdir(parents=True, exist_ok=True)
    encoded = content.encode("utf-8")
    target.write_bytes(encoded)
    return {"path": rel, "etag": _etag_for_bytes(encoded), "owner": owner}


@router.get("/search")
def api_vault_search(q: str = "", limit: int = 20) -> dict[str, Any]:
    if not q.strip():
        return {"items": []}
    capped = max(1, min(limit, 50))
    settings = get_settings()
    store = Store(settings.db_path())
    items = store.search_note_index(q.strip(), limit=capped)
    return {
        "items": [
            {"note_path": row["note_path"], "title": row["title"], "kind": row.get("kind")}
            for row in items
        ],
    }


@router.get("/conflicts", response_model=VaultConflictList)
def api_vault_conflicts(limit: int = 50) -> dict[str, Any]:
    settings = get_settings()
    store = Store(settings.db_path())
    items = store.list_vault_conflicts(limit=limit)
    return {"items": items}


class VaultFileCreate(BaseModel):
    path: str = Field(..., min_length=1, max_length=2048)
    content: str = Field(default="# New note\n\n", max_length=5_000_000)


class VaultFileMove(BaseModel):
    from_path: str = Field(..., min_length=1, max_length=2048)
    to_path: str = Field(..., min_length=1, max_length=2048)
    rewrite_links: bool = True


class VaultFolderCreate(BaseModel):
    path: str = Field(default="", max_length=2048)
    name: str = Field(..., min_length=1, max_length=256)


class VaultTrashRestore(BaseModel):
    trash_key: str = Field(..., min_length=1, max_length=4096)
    original_path: str = Field(..., min_length=1, max_length=2048)


@router.post("/file")
def api_vault_create_file(body: VaultFileCreate) -> dict[str, Any]:
    settings = get_settings()
    vault = settings.resolved_vault_dir()
    rel = safe_vault_relative(body.path)
    try:
        require_markdown_path(rel)
        assert_user_owned_path(rel, "user", action="create")
    except VaultPolicyError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if "/" in rel:
        parent, name = rel.rsplit("/", 1)
    else:
        parent, name = "", rel
    try:
        if name.lower().endswith(".md"):
            created = create_note(vault, parent, name, body.content)
        else:
            created = create_note(vault, parent, name, body.content)
    except VaultFsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store = Store(settings.db_path())
    reindex_note(store, vault, created)
    raw = resolve_vault_path(vault, created).read_bytes()
    return {"path": created, "etag": _etag_for_bytes(raw)}


@router.patch("/file")
def api_vault_move_file(body: VaultFileMove) -> dict[str, Any]:
    settings = get_settings()
    vault = settings.resolved_vault_dir()
    store = Store(settings.db_path())
    from_rel = safe_vault_relative(body.from_path)
    to_rel = safe_vault_relative(body.to_path)
    try:
        require_markdown_path(from_rel)
        require_markdown_path(to_rel)
        manifest = store.get_vault_manifest(from_rel)
        src_text = None
        src_path = resolve_vault_path(vault, from_rel)
        if src_path.is_file():
            src_text = normalize_note_text(src_path.read_text(encoding="utf-8"))
        owner = note_owner(manifest, src_text)
        assert_user_owned_path(from_rel, owner, action="move")
        assert_user_owned_path(to_rel, "user", action="create")
    except VaultPolicyError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    try:
        new_rel = move_path(vault, body.from_path, body.to_path)
    except VaultFsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.delete_vault_manifest(body.from_path)
    store.delete_note_index(body.from_path)
    manifest = store.get_vault_manifest(body.to_path)
    if manifest:
        store.upsert_vault_manifest(
            body.to_path,
            page_id=manifest.get("page_id"),
            owner=manifest.get("owner", "user"),
            generated_sha=manifest.get("generated_sha"),
        )
    reindex_note(store, vault, new_rel)
    rewritten: list[str] = []
    if body.rewrite_links:
        rewritten = rewrite_wikilinks(vault, body.from_path, new_rel)
    return {"path": new_rel, "rewritten_notes": rewritten}


@router.delete("/file")
def api_vault_delete_file(
    path: str,
    if_match: str | None = Header(default=None, alias="If-Match"),
) -> dict[str, Any]:
    settings = get_settings()
    vault = settings.resolved_vault_dir()
    rel = safe_vault_relative(path)
    target = resolve_vault_path(vault, rel)
    if not target.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    store = Store(settings.db_path())
    manifest = store.get_vault_manifest(rel)
    try:
        old_text = normalize_note_text(target.read_text(encoding="utf-8"))
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=415, detail="File is not valid UTF-8") from exc
    owner = note_owner(manifest, old_text)
    try:
        assert_user_owned_path(rel, owner, action="delete")
    except VaultPolicyError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    if if_match:
        current = _etag_for_bytes(target.read_bytes())
        if if_match != current:
            raise HTTPException(status_code=409, detail="etag mismatch")
    try:
        trash_key, original = trash_path(vault, rel)
    except VaultFsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    store.delete_vault_manifest(rel)
    store.delete_note_index(rel)
    return {"trash_key": trash_key, "original_path": original}


@router.post("/folder")
def api_vault_create_folder(body: VaultFolderCreate) -> dict[str, Any]:
    settings = get_settings()
    vault = settings.resolved_vault_dir()
    try:
        created = create_folder(vault, body.path, body.name)
    except VaultFsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"path": created}


@router.delete("/folder")
def api_vault_delete_folder(path: str, recursive: bool = False) -> dict[str, Any]:
    settings = get_settings()
    vault = settings.resolved_vault_dir()
    rel = safe_vault_relative(path)
    try:
        assert_user_owned_path(rel, "user", action="folder")
    except VaultPolicyError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    target = resolve_vault_path(vault, rel)
    if not target.is_dir():
        raise HTTPException(status_code=404, detail="Folder not found")
    if not recursive and any(target.iterdir()):
        raise HTTPException(status_code=400, detail="Folder is not empty")
    try:
        trash_key, original = trash_path(vault, rel)
    except VaultFsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"trash_key": trash_key, "original_path": original}


@router.post("/trash/restore")
def api_vault_restore_trash(body: VaultTrashRestore) -> dict[str, Any]:
    settings = get_settings()
    vault = settings.resolved_vault_dir()
    store = Store(settings.db_path())
    try:
        restored = restore_trash(vault, body.trash_key, body.original_path)
    except VaultFsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    reindex_note(store, vault, restored)
    return {"path": restored}
