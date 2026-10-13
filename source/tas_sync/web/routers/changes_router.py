from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter

from tas_sync.config import get_settings
from tas_sync.store.db import Store

router = APIRouter(prefix="/api/changes", tags=["changes"])


@router.get("")
def api_changes(
    limit: int = 50,
    offset: int = 0,
    run_id: int | None = None,
    change_type: str | None = None,
    source_id: str | None = None,
    q: str | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    store = Store(settings.db_path())
    return store.list_changes(
        limit=limit,
        offset=offset,
        run_id=run_id,
        change_type=change_type or None,
        source_id=source_id or None,
        q=q,
    )


@router.get("/legacy")
def api_changes_legacy(limit: int = 100) -> list[dict[str, Any]]:
    """Backward-compatible flat list (deprecated)."""
    settings = get_settings()
    store = Store(settings.db_path())
    page = store.list_changes(limit=limit, offset=0)
    return page["items"]


@router.get("/runs")
def api_change_runs(limit: int = 30) -> list[dict[str, Any]]:
    settings = get_settings()
    return Store(settings.db_path()).list_runs(limit)
