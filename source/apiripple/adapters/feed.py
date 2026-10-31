"""An RSS, Atom or GitHub releases feed: one changelog document per entry (v4 A5)."""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel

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
from apiripple.parse.feed import FeedError, entry_document, parse_feed
from apiripple.parse.models import PageDocument
from apiripple.registry.spec import SourceSpec
from apiripple.registry.urls import UnsafeUrlError, canonicalize_url, host_allowed, host_of
from apiripple.store.db import content_hash_bytes


class FeedConfig(BaseModel):
    pass


def _slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:80] or "entry"


class FeedAdapter:
    kind = "feed"
    version = "1"
    title = "Release feed"
    summary = "Reads an RSS, Atom or GitHub releases feed. Each entry becomes a changelog note, and entries are never removed."  # noqa: E501
    target_roles = ("feed",)
    # A feed shows only its latest entries, so an entry that scrolls out is not a removal.
    capabilities = AdapterCaps(bundle=True, append_only=True, empty_ok=True, max_targets=1)

    def config_schema(self) -> type[BaseModel]:
        return FeedConfig

    def claims_url(self, url: str) -> bool:
        lower = url.lower().split("?")[0]
        return lower.endswith((".atom", ".rss", ".xml")) or "/releases.atom" in lower

    def validate(self, src: SourceSpec) -> list[Issue]:
        targets = src.targets_for("feed")
        if not targets:
            return [Issue("error", "targets", "Add the URL of the feed.")]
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
            ResolvedTarget(t["role"], t["url"], t.get("label") or "")
            for t in ctx.spec.targets_for("feed")
        ][:1]

    async def fetch_bundle(
        self, ctx: SourceContext, resolved: list[ResolvedTarget]
    ) -> BundleResult:
        out = BundleResult()
        for target in resolved:
            prior = ctx.prior.get(target.url, {})
            res = await ctx.client.get(
                target.url, etag=prior.get("etag"), last_modified=prior.get("last_modified")
            )
            if res.not_modified:
                out.not_modified = True
                out.state[target.url] = prior
                continue
            if res.error or res.status_code != 200:
                out.failures.append(f"{target.url}: {res.error or res.status_code}")
                continue
            try:
                feed = parse_feed(res.body)
            except FeedError as exc:
                out.failures.append(f"{target.url}: {exc}")
                continue
            out.raw.append((content_hash_bytes(res.body), res.body))
            out.state[target.url] = {"etag": res.etag, "last_modified": res.last_modified}
            for entry in feed.entries:
                slug = _slug(entry.entry_id)
                page = DiscoveredPage(
                    source_id=ctx.spec.id,
                    api_name=_slug(ctx.spec.display_name),
                    api_title=feed.title or ctx.spec.display_name,
                    doc_version="",
                    display_name=entry.title[:120],
                    url_path=slug,
                    cdn_source=f"{target.url}#{entry.entry_id}",
                    portal_url=entry.link or target.url,
                    breadcrumb=[],
                    url_path_chain=[slug],
                    is_changelog=True,
                )
                out.artifacts.append(page)
                out.documents.append(
                    entry_document(
                        entry,
                        source_id=ctx.spec.id,
                        feed_url=target.url,
                        feed_title=feed.title or ctx.spec.display_name,
                        page=page,
                    )
                )
        return out

    async def discover(self, ctx: SourceContext, resolved: list[ResolvedTarget]) -> Discovery:
        bundle = await self.fetch_bundle(ctx, resolved)
        return Discovery(artifacts=bundle.artifacts, failures=bundle.failures)

    async def refresh(self, ctx: SourceContext, artifact: DiscoveredPage) -> DiscoveredPage | None:
        return None

    def parse(
        self, ctx: SourceContext, artifact: DiscoveredPage, body: bytes
    ) -> list[PageDocument]:
        return []

    def stable_key(self, artifact: DiscoveredPage) -> str:
        return artifact.cdn_source

    def render_bases(self, ctx: SourceContext) -> tuple[str, str]:
        return "", ""

    def diff(self, key: str, previous: dict[str, Any] | None, current: PageDocument):  # type: ignore[no-untyped-def]
        return diff_text(key, previous, current)
