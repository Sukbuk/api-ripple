from __future__ import annotations

from rich.console import Console

from tas_sync.config import Settings, enabled_sources, load_sources
from tas_sync.discovery.toc import DiscoveredPage, discover_from_toc_json
from tas_sync.fetch.client import FetchClient, fetch_json
from tas_sync.sources.scope import SourceScope, filter_discovered_pages

console = Console()


async def discover_sources(
    client: FetchClient,
    settings: Settings,
    source_filter: list[str] | None = None,
    sync_scope: SourceScope | None = None,
) -> tuple[list[DiscoveredPage], list[str]]:
    sf = load_sources(settings)
    pages: list[DiscoveredPage] = []
    failures: list[str] = []
    for src in enabled_sources(settings):
        if source_filter and src.id not in source_filter:
            continue
        url = f"{sf.toc_base_url}/{src.id}.json"
        status, toc, err = await fetch_json(client, url)
        if err or not toc:
            console.print(f"[red]TOC failed[/red] {src.id}: {err or status}")
            failures.append(src.id)
            continue
        batch = discover_from_toc_json(src.id, src.title, sf.portal_base_url, toc)
        src_scope = sync_scope or SourceScope.from_json(src.scope)
        if src_scope and src_scope.mode != "whole":
            batch = filter_discovered_pages(batch, source_ids=None, scope=src_scope)
        pages.extend(batch)
    return pages, failures
