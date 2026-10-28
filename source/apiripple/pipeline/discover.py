from __future__ import annotations

from rich.console import Console

from apiripple.config import Settings, enabled_sources, load_sources
from apiripple.discovery.toc import DiscoveredPage, discover_from_toc_json
from apiripple.fetch.client import FetchClient, fetch_json
from apiripple.sources.scope import SourceScope, filter_discovered_pages

console = Console()


def dedupe_discovered_pages(pages: list[DiscoveredPage]) -> list[DiscoveredPage]:
    """Keep first TOC entry per (source_id, cdn_source) to avoid duplicate page_key writes."""
    seen: set[tuple[str, str]] = set()
    out: list[DiscoveredPage] = []
    for page in pages:
        key = (page.source_id, page.cdn_source)
        if key in seen:
            continue
        seen.add(key)
        out.append(page)
    return out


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
        status, toc, err = await fetch_json(client, url, settings=settings)
        if err or not toc:
            console.print(f"[red]TOC failed[/red] {src.id}: {err or status}")
            failures.append(src.id)
            continue
        batch = discover_from_toc_json(src.id, src.title, sf.portal_base_url, toc)
        src_scope = sync_scope or SourceScope.from_json(src.scope)
        if src_scope and src_scope.mode != "whole":
            batch = filter_discovered_pages(batch, source_ids=None, scope=src_scope)
        pages.extend(batch)
    return dedupe_discovered_pages(pages), failures
