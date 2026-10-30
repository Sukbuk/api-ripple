"""Exactly the web pages the user lists (v4 A5). Text only: it can never claim a breaking change."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlsplit

from pydantic import BaseModel, Field

from apiripple.adapters.base import (
    AdapterCaps,
    BundleResult,
    Discovery,
    Issue,
    ResolvedTarget,
    SourceContext,
)
from apiripple.diff.text_rules import diff_text
from apiripple.discovery.toc import DiscoveredPage
from apiripple.fetch.policy import FetchPolicy
from apiripple.parse.generic_html import parse_generic
from apiripple.parse.models import PageDocument
from apiripple.registry.spec import SourceSpec
from apiripple.registry.urls import UnsafeUrlError, canonicalize_url, host_allowed, host_of

MAX_PAGES = 100


class UrlListConfig(BaseModel):
    # CSS selectors for parts of the page that are not content (cookie banners, menus).
    ignore_selectors: list[str] = Field(default_factory=list, max_length=30)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "page"


class UrlListAdapter:
    kind = "url_list"
    version = "1"
    title = "Web pages"
    summary = "Reads exactly the pages you list and tracks their text. Text changes are never labelled breaking."  # noqa: E501
    target_roles = ("page",)
    capabilities = AdapterCaps(multi_target=True, max_targets=MAX_PAGES)
    # The artifact is fetched from its own address, not from a base URL plus a path.
    direct_urls = True

    def config_schema(self) -> type[BaseModel]:
        return UrlListConfig

    def claims_url(self, url: str) -> bool:
        return False  # the catch-all: never claimed automatically

    def validate(self, src: SourceSpec) -> list[Issue]:
        try:
            UrlListConfig.model_validate(src.adapter_config)
        except ValueError as exc:
            return [Issue("error", "adapter_config", str(exc).splitlines()[0])]
        targets = src.targets_for("page")
        if not targets:
            return [Issue("error", "targets", "Add at least one page URL.")]
        issues: list[Issue] = []
        for target in targets:
            try:
                canonicalize_url(target["url"])
                host = host_of(target["url"])
            except (UnsafeUrlError, ValueError):
                issues.append(Issue("error", "targets", f"{target['url']!r} is not a usable URL"))
                continue
            if not host_allowed(host, list(src.allowed_hosts)):
                issues.append(Issue("error", "allowed_hosts", f"{host} is not an allowed host"))
        return issues

    def fetch_policy(self, src: SourceSpec) -> FetchPolicy:
        return FetchPolicy.for_hosts(src.allowed_hosts)

    def resolve(self, ctx: SourceContext) -> list[ResolvedTarget]:
        return [
            ResolvedTarget("page", t["url"], t.get("label") or "")
            for t in ctx.spec.targets_for("page")
        ]

    async def discover(self, ctx: SourceContext, resolved: list[ResolvedTarget]) -> Discovery:
        """The listed pages are the documents; nothing is fetched to find them."""
        found = Discovery()
        seen: set[str] = set()
        host_name = ctx.spec.display_name
        for target in resolved:
            if target.url in seen:
                continue
            seen.add(target.url)
            parts = urlsplit(target.url)
            slug = (
                _slug(f"{parts.hostname}{parts.path}")
                if parts.path.strip("/")
                else _slug(parts.hostname or "page")
            )
            found.artifacts.append(
                DiscoveredPage(
                    source_id=ctx.spec.id,
                    api_name=_slug(host_name),
                    api_title=host_name,
                    doc_version="",
                    display_name=target.label or target.url,
                    url_path=slug,
                    cdn_source=target.url,
                    portal_url=target.url,
                    breadcrumb=[],
                    url_path_chain=[slug],
                )
            )
        return found

    async def refresh(self, ctx: SourceContext, artifact: DiscoveredPage) -> DiscoveredPage | None:
        return None

    def parse(
        self, ctx: SourceContext, artifact: DiscoveredPage, body: bytes
    ) -> list[PageDocument]:
        config = UrlListConfig.model_validate(ctx.spec.adapter_config)
        parsed = parse_generic(
            artifact,
            body,
            source_title=ctx.spec.display_name,
            ignore_selectors=config.ignore_selectors,
        )
        ctx.notices.extend(parsed.notices)
        return [parsed.document]

    def stable_key(self, artifact: DiscoveredPage) -> str:
        return artifact.cdn_source

    def render_bases(self, ctx: SourceContext) -> tuple[str, str]:
        return "", ""

    def diff(self, key: str, previous: dict[str, Any] | None, current: PageDocument):  # type: ignore[no-untyped-def]
        return diff_text(key, previous, current)

    async def fetch_bundle(
        self, ctx: SourceContext, resolved: list[ResolvedTarget]
    ) -> BundleResult:
        raise NotImplementedError("url_list fetches one page at a time")
