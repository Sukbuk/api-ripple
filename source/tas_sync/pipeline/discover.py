from __future__ import annotations

from rich.console import Console

from tas_sync.config import Settings, enabled_sources, load_sources
from tas_sync.discovery.toc import DiscoveredPage, discover_from_toc_json
from tas_sync.fetch.client import FetchClient, fetch_json

console = Console()


async def discover_sources(
    client: FetchClient,
    settings: Settings,
    source_filter: list[str] | None = None,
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
        pages.extend(
            discover_from_toc_json(src.id, src.title, sf.portal_base_url, toc)
        )
    return pages, failures
