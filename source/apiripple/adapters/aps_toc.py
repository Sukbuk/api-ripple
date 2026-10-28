from __future__ import annotations

from apiripple.config import Settings
from apiripple.discovery.toc import DiscoveredPage
from apiripple.fetch.client import FetchClient
from apiripple.pipeline.discover import discover_sources
from apiripple.sources.scope import SourceScope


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
