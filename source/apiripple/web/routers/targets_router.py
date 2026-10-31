from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from apiripple.config import get_settings, load_sources
from apiripple.fetch.client import FetchClient, fetch_json
from apiripple.fetch.policy import FetchPolicy
from apiripple.sources.resolver import TargetResolver
from apiripple.web.schemas import ResolveTargetResponse

router = APIRouter(prefix="/api/targets", tags=["targets"])


class ResolveRequest(BaseModel):
    url: str = Field(..., min_length=1, max_length=2048)


@router.post("/resolve", response_model=ResolveTargetResponse)
async def resolve_target(body: ResolveRequest) -> dict[str, Any]:
    settings = get_settings()
    sf = load_sources(settings)
    resolver = TargetResolver(settings)
    text = body.url.strip()

    toc_json: dict[str, Any] | None = None
    source_id: str | None = None
    if not text.startswith("http"):
        source_id = text
    else:
        import re

        m = re.search(
            r"/en/docs/([^/]+)/([^/]+)",
            text,
            flags=re.IGNORECASE,
        )
        if m:
            api_slug, version = m.group(1), m.group(2)
            for src in sf.sources:
                if src.id.startswith(api_slug) and version in src.id:
                    source_id = src.id
                    break
            if not source_id:
                source_id = f"{api_slug}_{version}"

    if source_id:
        url = f"{sf.toc_base_url}/{source_id}.json"
        client = FetchClient(
            user_agent=settings.user_agent,
            max_concurrency=2,
            requests_per_second=2.0,
            max_retries=2,
            policy=FetchPolicy.from_settings(settings),
        )
        try:
            status, toc, err = await fetch_json(client, url)
            if err or not toc:
                raise HTTPException(
                    status_code=404, detail=f"TOC not found for {source_id}: {err or status}"
                )
            toc_json = toc
        finally:
            await client.aclose()

    resolved = resolver.resolve(text, toc_json=toc_json, source_id=source_id)
    if not resolved:
        raise HTTPException(status_code=404, detail="Could not resolve URL to a docs scope")
    return {
        "source_id": resolved.source_id,
        "title": resolved.title,
        "scope_kind": resolved.scope_kind,
        "node_path": resolved.node_path,
        "page_count": resolved.page_count,
        "preview": resolved.preview,
        "scope": resolved.scope.to_json(),
    }
