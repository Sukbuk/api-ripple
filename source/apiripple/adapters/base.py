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
from apiripple.diff.engine import PageChangeSet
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
    # One request returns many documents (a spec, a feed). The adapter implements `fetch_bundle`.
    bundle: bool = False
    # Documents leave the source on their own (a feed's window slides); absence is not removal.
    append_only: bool = False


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
    # What the last successful run learned about each target (ETag, digest). Read-only here.
    prior: dict[str, Any] = field(default_factory=dict)
    # Things the user should know about this run: a page that looks empty, an analysis that was
    # skipped. They end up in the run record; they never change what is published.
    notices: list[str] = field(default_factory=list)


@dataclass
class Discovery:
    artifacts: list[DiscoveredPage] = field(default_factory=list)
    # Targets that could not be read. Any entry makes the discovery unhealthy and unusable as
    # evidence that a document was removed.
    failures: list[str] = field(default_factory=list)

    @property
    def healthy(self) -> bool:
        return not self.failures


@dataclass
class BundleResult:
    """What one fetch of a file that holds many documents produced."""

    documents: list[PageDocument] = field(default_factory=list)
    artifacts: list[DiscoveredPage] = field(default_factory=list)
    # The server said nothing changed: reuse every stored document of the source.
    not_modified: bool = False
    failures: list[str] = field(default_factory=list)
    # ``(digest, bytes)`` of each file read, kept so the next run can compare against it.
    raw: list[tuple[str, bytes]] = field(default_factory=list)
    # ``target url -> {etag, last_modified, digest}`` to remember after a successful run.
    state: dict[str, Any] = field(default_factory=dict)
    # ``page_key -> change items`` from a stronger detector than the built-in rules.
    classified: dict[str, list[Any]] = field(default_factory=dict)
    healthy_state: bool = True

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

    def diff(
        self, key: str, previous: dict[str, Any] | None, current: PageDocument
    ) -> PageChangeSet: ...

    async def fetch_bundle(
        self, ctx: SourceContext, resolved: list[ResolvedTarget]
    ) -> BundleResult: ...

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
