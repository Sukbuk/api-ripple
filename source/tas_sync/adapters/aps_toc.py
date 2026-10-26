from __future__ import annotations

from tas_sync.config import Settings
from tas_sync.discovery.toc import DiscoveredPage
from tas_sync.fetch.client import FetchClient
from tas_sync.pipeline.discover import discover_sources
from tas_sync.sources.scope import SourceScope


class ApsTocAdapter:
    kind = "aps_toc"

    def claims_url(self, url: str) -> bool:
        lower = url.lower()
        return "aps.autodesk.com" in lower or "developer.api.autodesk.com" in lower

    async def discover(
        self,
        client: FetchClient,
        settings: Settings,
        *,
        source_filter: list[str] | None = None,
        sync_scope: SourceScope | None = None,
    ) -> tuple[list[DiscoveredPage], list[str]]:
        return await discover_sources(client, settings, source_filter, sync_scope=sync_scope)
