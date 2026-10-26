from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from tas_sync.config import get_settings
from tas_sync.store.db import Store
from tas_sync.web.vault_paths import safe_vault_relative

router = APIRouter(prefix="/api/links", tags=["links"])


@router.get("")
def api_links(path: str, limit: int = 100) -> dict[str, Any]:
    rel = safe_vault_relative(path)
    if not rel:
        raise HTTPException(status_code=400, detail="path required")
    store = Store(get_settings().db_path())
    return {
        "path": rel,
        "outgoing": store.list_note_links(rel, direction="out", limit=limit),
        "incoming": store.list_note_links(rel, direction="in", limit=limit),
    }


@router.get("/graph")
def api_link_graph(limit: int = 500) -> dict[str, Any]:
    store = Store(get_settings().db_path())
    edges = store.list_link_edges(limit=limit)
    return {"edges": edges, "count": len(edges)}
