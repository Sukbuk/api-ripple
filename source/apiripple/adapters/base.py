from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel

from apiripple.config import Settings
from apiripple.discovery.toc import DiscoveredPage
from apiripple.fetch.client import FetchClient
from apiripple.sources.scope import SourceScope


@runtime_checkable
class SourceAdapter(Protocol):
    kind: str

    async def discover(
        self,
        client: FetchClient,
        settings: Settings,
        *,
        source_filter: list[str] | None = None,
        sync_scope: SourceScope | None = None,
    ) -> tuple[list[DiscoveredPage], list[str]]: ...

    def claims_url(self, url: str) -> bool: ...


class AdapterConfig(BaseModel):
    """Base config block for a source entry (extended per adapter)."""

    id: str
    title: str
    enabled: bool = True
    adapter: str = "aps_toc"
    scope: dict[str, Any] | None = None
