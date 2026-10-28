from __future__ import annotations

import asyncio
import re
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from apiripple.config import (
    SourceConfig,
    clear_settings_cache,
    get_settings,
    load_sources,
    save_sources,
)
from apiripple.fetch.client import FetchClient, fetch_json
from apiripple.fetch.policy import FetchPolicy
from apiripple.store.db import Store
from apiripple.web.schemas import SourceRecord

router = APIRouter(prefix="/api/sources", tags=["sources"])

_SOURCE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")


class SourceCreate(BaseModel):
    id: str
    title: str
    enabled: bool = True
    scope: dict[str, Any] | None = None


class SourcePatch(BaseModel):
    title: str | None = None
    enabled: bool | None = None
    scope: dict[str, Any] | None = None


def _validate_source_id(source_id: str) -> None:
    if not _SOURCE_ID_RE.match(source_id):
        raise HTTPException(status_code=400, detail="id must match ^[a-z0-9][a-z0-9._-]*$")


@router.get("", response_model=list[SourceRecord])
def list_sources() -> list[dict[str, Any]]:
    sf = load_sources()
    return [
        {"id": s.id, "title": s.title, "enabled": s.enabled, "scope": s.scope}
        for s in sf.sources
    ]


@router.post("")
def create_source(body: SourceCreate) -> dict[str, str]:
    _validate_source_id(body.id)
    sf = load_sources()
    if any(s.id == body.id for s in sf.sources):
        raise HTTPException(status_code=409, detail="Source id already exists")
    sf.sources.append(
        SourceConfig(id=body.id, title=body.title, enabled=body.enabled, scope=body.scope)
    )
    save_sources(sf)
    clear_settings_cache()
    return {"status": "created", "id": body.id}


@router.patch("/{source_id}")
def patch_source(source_id: str, body: SourcePatch) -> dict[str, str]:
    _validate_source_id(source_id)
    sf = load_sources()
    src = next((s for s in sf.sources if s.id == source_id), None)
    if not src:
        raise HTTPException(status_code=404, detail="Source not found")
    if body.title is not None:
        src.title = body.title
    if body.enabled is not None:
        src.enabled = body.enabled
    if body.scope is not None:
        src.scope = body.scope
    save_sources(sf)
    clear_settings_cache()
    return {"status": "ok"}


@router.delete("/{source_id}")
def delete_source(source_id: str) -> dict[str, str]:
    _validate_source_id(source_id)
    sf = load_sources()
    before = len(sf.sources)
    sf.sources = [s for s in sf.sources if s.id != source_id]
    if len(sf.sources) == before:
        raise HTTPException(status_code=404, detail="Source not found")
    save_sources(sf)
    clear_settings_cache()
    return {"status": "deleted"}


@router.post("/{source_id}/validate")
async def validate_source(source_id: str) -> dict[str, Any]:
    _validate_source_id(source_id)
    sf = load_sources()
    src = next((s for s in sf.sources if s.id == source_id), None)
    if not src:
        raise HTTPException(status_code=404, detail="Source not found")
    settings = get_settings()
    url = f"{sf.toc_base_url}/{source_id}.json"
    client = FetchClient(
        user_agent=settings.user_agent,
        max_concurrency=2,
        requests_per_second=2.0,
        max_retries=2,
        policy=FetchPolicy.from_settings(settings),
    )
    try:
        status, _, err = await fetch_json(client, url)
    finally:
        await client.aclose()
    ok = err is None and status == 200
    return {"source_id": source_id, "ok": ok, "status": status, "error": err}


@router.get("/stats")
def source_stats() -> list[dict[str, Any]]:
    settings = get_settings()
    store = Store(settings.db_path())
    with store.connect() as conn:
        page_rows = conn.execute(
            """
            SELECT source_id, COUNT(*) AS pages
            FROM pages GROUP BY source_id
            """
        ).fetchall()
        endpoint_rows = conn.execute(
            """
            SELECT json_extract(props_json, '$.source_id') AS source_id, COUNT(*) AS endpoints
            FROM entities
            WHERE entity_type = 'Endpoint'
            GROUP BY source_id
            """
        ).fetchall()
        change_rows = conn.execute(
            """
            SELECT p.source_id, MAX(c.id) AS last_change_id
            FROM changes c
            JOIN pages p ON p.page_key = c.page_key
            GROUP BY p.source_id
            """
        ).fetchall()
    pages_map = {r["source_id"]: r["pages"] for r in page_rows}
    ep_map = {r["source_id"]: r["endpoints"] for r in endpoint_rows if r["source_id"]}
    ch_map = {r["source_id"]: r["last_change_id"] for r in change_rows}
    sf = load_sources()
    out: list[dict[str, Any]] = []
    for src in sf.sources:
        out.append(
            {
                "source_id": src.id,
                "title": src.title,
                "enabled": src.enabled,
                "pages": pages_map.get(src.id, 0),
                "endpoints": ep_map.get(src.id, 0),
                "last_change_id": ch_map.get(src.id),
            }
        )
    return out
