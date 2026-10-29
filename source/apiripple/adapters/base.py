"""The connector contract (v4 doc 32 section 3).

A connector owns how to discover and understand a provider. Shared services own fetching,
storage, diffing and publishing. ``ctx.client`` is the only network path a connector gets, and it
is bound to the policy the connector itself returns from ``fetch_policy``.

``parse`` returns ``PageDocument`` today; the neutral ``core.document.Document`` is derived from
it with ``document_from_page``. Making ``Document`` the stored model waits for the second
connector (A5), where it has behaviour to prove.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel

from apiripple.config import Settings
from apiripple.discovery.toc import DiscoveredPage
from apiripple.fetch.client import FetchClient
from apiripple.fetch.policy import FetchPolicy
from apiripple.parse.models import PageDocument
from apiripple.registry.spec import SourceSpec
from apiripple.sources.scope import SourceScope


@dataclass(frozen=True)
class AdapterCaps:
    preview: bool = False
    multi_target: bool = False
    operations: bool = False
    max_targets: int = 1
    # True when a source may legitimately have no documents; otherwise zero is a failed run.
    empty_ok: bool = False


@dataclass(frozen=True)
class Issue:
    level: str  # "error" | "warning"
    field: str
    message: str


@dataclass(frozen=True)
class ResolvedTarget:
    role: str
    url: str
    label: str = ""


@dataclass
class SourceContext:
    spec: SourceSpec
    settings: Settings
    client: FetchClient
    scope: SourceScope | None = None


@dataclass
class Discovery:
    artifacts: list[DiscoveredPage] = field(default_factory=list)
    # Targets that could not be read. Any entry makes the discovery unhealthy and unusable as
    # evidence that a document was removed.
    failures: list[str] = field(default_factory=list)

    @property
    def healthy(self) -> bool:
        return not self.failures


@runtime_checkable
class SourceAdapter(Protocol):
    kind: str
    version: str
    target_roles: tuple[str, ...]
    capabilities: AdapterCaps

    def config_schema(self) -> type[BaseModel]: ...

    def validate(self, src: SourceSpec) -> list[Issue]: ...

    def fetch_policy(self, src: SourceSpec) -> FetchPolicy: ...

    def resolve(self, ctx: SourceContext) -> list[ResolvedTarget]: ...

    async def discover(self, ctx: SourceContext, resolved: list[ResolvedTarget]) -> Discovery: ...

    async def refresh(
        self, ctx: SourceContext, artifact: DiscoveredPage
    ) -> DiscoveredPage | None: ...

    def parse(
        self, ctx: SourceContext, artifact: DiscoveredPage, body: bytes
    ) -> list[PageDocument]: ...

    def stable_key(self, artifact: DiscoveredPage) -> str: ...

    def render_bases(self, ctx: SourceContext) -> tuple[str, str]:
        """``(page_base_url, portal_base_url)``: where artifacts are fetched and shown from."""
        ...

    def claims_url(self, url: str) -> bool: ...


class AdapterConfig(BaseModel):
    """Base config block for a source entry (extended per adapter)."""

    id: str
    title: str
    enabled: bool = True
    adapter: str = "aps_toc"
    scope: dict[str, Any] | None = None
