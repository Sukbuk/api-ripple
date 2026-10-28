from __future__ import annotations

import asyncio
from typing import Any

from apiripple.config import Settings, get_settings
from apiripple.fetch.client import FetchClient
from apiripple.fetch.policy import FetchPolicy
from apiripple.notify.hub import emit_notification_event
from apiripple.pipeline.discover import discover_sources
from apiripple.store.db import Store


async def _discover_count(settings: Settings, source_id: str) -> int:
    client = FetchClient(
        user_agent=settings.user_agent,
        max_concurrency=settings.max_concurrency,
        requests_per_second=settings.requests_per_second,
        max_retries=settings.max_retries,
        policy=FetchPolicy.from_settings(settings),
    )
    try:
        pages, _failures = await discover_sources(
            client,
            settings,
            source_filter=[source_id],
        )
        return len(pages)
    finally:
        await client.aclose()


def run_toc_probes(store: Store | None = None) -> dict[str, Any]:
    """Compare TOC page counts; emit source.stale / source.toc_changed events."""
    settings = get_settings()
    store = store or Store(settings.db_path())
    store.init_schema()
    results: dict[str, Any] = {"sources": {}}
    from apiripple.config import enabled_sources

    for src in enabled_sources(settings):
        source_id = src.id
        count = asyncio.run(_discover_count(settings, source_id))
        prev = store.get_source_probe_state(source_id)
        store.upsert_source_probe_state(source_id, count, {"source_id": source_id})
        delta = None
        if prev is not None:
            delta = count - int(prev.get("page_count") or 0)
            if delta > 0:
                emit_notification_event(
                    store,
                    "source.toc_changed",
                    {
                        "source_id": source_id,
                        "previous_count": prev.get("page_count"),
                        "page_count": count,
                        "delta": delta,
                    },
                    dedupe_key=f"toc:{source_id}:{count}",
                )
        results["sources"][source_id] = {"page_count": count, "delta": delta}
    return results
