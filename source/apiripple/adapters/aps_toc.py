"""Autodesk Platform Services documentation, discovered from per-API TOC JSON files."""

from __future__ import annotations

from pydantic import BaseModel
from rich.console import Console

from apiripple.adapters.base import (
    AdapterCaps,
    Discovery,
    Issue,
    ResolvedTarget,
    SourceContext,
)
from apiripple.discovery.toc import DiscoveredPage, discover_from_toc_json
from apiripple.fetch.client import fetch_json
from apiripple.fetch.policy import FetchPolicy
from apiripple.identity.page_id import compute_page_id
from apiripple.parse.html_parser import parse_html_page
from apiripple.parse.models import PageDocument
from apiripple.pipeline.discover import dedupe_discovered_pages
from apiripple.registry.spec import SourceSpec
from apiripple.registry.urls import UnsafeUrlError, host_allowed, host_of
from apiripple.sources.scope import SourceScope, filter_discovered_pages

console = Console()


class ApsTocConfig(BaseModel):
    toc_base_url: str
    page_base_url: str
    portal_base_url: str


class ApsTocAdapter:
    kind = "aps_toc"
    # Bump when discovery or parsing output changes; it is recorded on every run.
    version = "1"
    title = "Autodesk documentation (APS)"
    summary = "Reads a documentation contents file and every page it lists. Best for APS portal documentation."  # noqa: E501
    target_roles = ("toc",)
    capabilities = AdapterCaps(multi_target=True, operations=True, max_targets=50)

    def config_schema(self) -> type[BaseModel]:
        return ApsTocConfig

    def claims_url(self, url: str) -> bool:
        lower = url.lower()
        return "aps.autodesk.com" in lower or "developer.api.autodesk.com" in lower

    def validate(self, src: SourceSpec) -> list[Issue]:
        try:
            cfg = ApsTocConfig.model_validate(src.adapter_config)
        except ValueError as exc:
            return [Issue("error", "adapter_config", str(exc).splitlines()[0])]
        issues: list[Issue] = []
        for name in ("toc_base_url", "page_base_url", "portal_base_url"):
            url = getattr(cfg, name)
            try:
                host = host_of(url)
            except (UnsafeUrlError, ValueError):
                issues.append(Issue("error", name, f"{url!r} is not a usable URL"))
                continue
            if not host_allowed(host, list(src.allowed_hosts)):
                issues.append(
                    Issue("error", "allowed_hosts", f"{host} ({name}) is not an allowed host")
                )
        return issues

    def fetch_policy(self, src: SourceSpec) -> FetchPolicy:
        return FetchPolicy.for_hosts(src.allowed_hosts)

    def _config(self, ctx: SourceContext) -> ApsTocConfig:
        return ApsTocConfig.model_validate(ctx.spec.adapter_config)

    def resolve(self, ctx: SourceContext) -> list[ResolvedTarget]:
        targets = [
            ResolvedTarget(t["role"], t["url"], t.get("label") or "")
            for t in ctx.spec.targets_for("toc")
        ]
        if targets:
            return targets
        return [ResolvedTarget("toc", f"{self._config(ctx).toc_base_url}/{ctx.spec.id}.json")]

    async def discover(self, ctx: SourceContext, resolved: list[ResolvedTarget]) -> Discovery:
        cfg = self._config(ctx)
        scope = ctx.scope or SourceScope.from_json(ctx.spec.scope)
        found = Discovery()
        pages: list[DiscoveredPage] = []
        for target in resolved:
            status, toc, err = await fetch_json(ctx.client, target.url)
            if err or not toc:
                console.print(f"[red]TOC failed[/red] {ctx.spec.id}: {err or status}")
                found.failures.append(target.url)
                continue
            batch = discover_from_toc_json(
                ctx.spec.id, ctx.spec.display_name, cfg.portal_base_url, toc
            )
            if scope and scope.mode != "whole":
                batch = filter_discovered_pages(batch, source_ids=None, scope=scope)
            pages.extend(batch)
        found.artifacts = dedupe_discovered_pages(pages)
        return found

    async def refresh(self, ctx: SourceContext, artifact: DiscoveredPage) -> DiscoveredPage | None:
        """Re-read the TOC for a page whose CDN path 404s, through the run's own client."""
        cfg = self._config(ctx)
        for target in self.resolve(ctx):
            _status, toc, err = await fetch_json(ctx.client, target.url)
            if err or not toc:
                continue
            for page in discover_from_toc_json(
                ctx.spec.id, ctx.spec.display_name, cfg.portal_base_url, toc
            ):
                if page.url_path == artifact.url_path:
                    return page
        return None

    def parse(
        self, ctx: SourceContext, artifact: DiscoveredPage, body: bytes
    ) -> list[PageDocument]:
        return [parse_html_page(artifact, body)]

    def stable_key(self, artifact: DiscoveredPage) -> str:
        return compute_page_id(artifact)

    def render_bases(self, ctx: SourceContext) -> tuple[str, str]:
        cfg = self._config(ctx)
        return cfg.page_base_url, cfg.portal_base_url

    def diff(self, key, previous, current):  # type: ignore[no-untyped-def]
        from apiripple.diff.engine import diff_documents

        return diff_documents(page_key=key, previous=previous, current=current)

    async def fetch_bundle(self, ctx, resolved):  # type: ignore[no-untyped-def]
        raise NotImplementedError("aps_toc fetches one page at a time")
