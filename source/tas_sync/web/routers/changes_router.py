from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter

from tas_sync.config import get_settings
from tas_sync.store.db import Store

router = APIRouter(prefix="/api/changes", tags=["changes"])


@router.get("")
def api_changes(limit: int = 100) -> list[dict[str, Any]]:
    settings = get_settings()
    with Store(settings.db_path()).connect() as conn:
        rows = conn.execute(
            """
            SELECT c.*, p.display_name, p.portal_url
            FROM changes c
            LEFT JOIN pages p ON p.page_key = c.page_key
            ORDER BY c.id DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
    out = []
    for row in rows:
        item = dict(row)
        item["detail"] = json.loads(item.pop("detail_json"))
        out.append(item)
    return out
