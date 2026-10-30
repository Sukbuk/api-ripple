"""An OpenAPI 3.0 or 3.1 spec, one document per operation (v4 A5)."""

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
from apiripple.diff import oasdiff
from apiripple.diff.openapi_rules import diff_openapi
from apiripple.discovery.toc import DiscoveredPage
from apiripple.fetch.policy import FetchPolicy
from apiripple.parse.models import PageDocument
from apiripple.parse.openapi import SpecError, parse_spec
from apiripple.registry.spec import SourceSpec
from apiripple.registry.urls import UnsafeUrlError, canonicalize_url, host_allowed, host_of
from apiripple.store.db import content_hash_bytes, page_key


class OpenApiConfig(BaseModel):
    # Run oasdiff when it is installed, and keep the built-in comparison when it is not.
    use_oasdiff: bool = False
    oasdiff_path: str = ""


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "op"


def artifact_for(doc: PageDocument) -> DiscoveredPage:
    method, _, path = doc.url_path.partition(" ")
    return DiscoveredPage(
        source_id=doc.source_id,
        api_name=doc.api_name,
        api_title=doc.api_title,
        doc_version=doc.doc_version,
        display_name=doc.display_name,
        url_path=doc.url_path,
        cdn_source=doc.cdn_source,
        portal_url=doc.portal_url,
        breadcrumb=list(doc.breadcrumb),
        # Identity is the operation, not its tag: re-tagging an operation must not look like a
        # removal and an addition.
        url_path_chain=[f"{method.lower()}-{_slug(path)}"],
    )


class OpenApiAdapter:
    kind = "openapi"
    version = "1"
    title = "OpenAPI spec"
    summary = "Reads one OpenAPI 3.0 or 3.1 file (JSON or YAML) and tracks every operation. It can prove which changes may break a client."  # noqa: E501
    target_roles = ("spec",)
    capabilities = AdapterCaps(preview=True, operations=True, max_targets=1, bundle=True)

    def config_schema(self) -> type[BaseModel]:
        return OpenApiConfig

    def claims_url(self, url: str) -> bool:
        lower = url.lower().split("?")[0]
        return lower.endswith((".json", ".yaml", ".yml")) and "openapi" in lower

    def validate(self, src: SourceSpec) -> list[Issue]:
        try:
            OpenApiConfig.model_validate(src.adapter_config)
        except ValueError as exc:
            return [Issue("error", "adapter_config", str(exc).splitlines()[0])]
        targets = src.targets_for("spec")
        if not targets:
            return [Issue("error", "targets", "Add the URL of the OpenAPI file.")]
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
            for t in ctx.spec.targets_for("spec")
        ][:1]

    async def fetch_bundle(
        self, ctx: SourceContext, resolved: list[ResolvedTarget]
    ) -> BundleResult:
        out = BundleResult()
        config = OpenApiConfig.model_validate(ctx.spec.adapter_config)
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
                parsed = parse_spec(res.body, source_id=ctx.spec.id, spec_url=target.url)
            except SpecError as exc:
                out.failures.append(f"{target.url}: {exc}")
                continue
            digest = content_hash_bytes(res.body)
            out.documents.extend(parsed.documents)
            out.raw.append((digest, res.body))
            out.state[target.url] = {
                "etag": res.etag,
                "last_modified": res.last_modified,
                "digest": digest,
            }
            ctx.notices.extend(parsed.warnings)
            if config.use_oasdiff and prior.get("digest") and prior["digest"] != digest:
                self._classify(ctx, config, out, target.url, prior["digest"], res.body)
        out.artifacts = [artifact_for(d) for d in out.documents]
        return out

    def _classify(
        self,
        ctx: SourceContext,
        config: OpenApiConfig,
        out: BundleResult,
        url: str,
        previous_digest: str,
        body: bytes,
    ) -> None:
        digest = previous_digest.removeprefix("sha256:")
        stored = ctx.settings.raw_html_dir() / digest[:2] / f"{digest}.html"
        if not stored.is_file():
            ctx.notices.append(
                "Contract analysis unavailable: the previous spec is no longer stored. "
                "The built-in comparison was used."
            )
            return
        result = oasdiff.analyse(
            stored.read_bytes(), body, binary_path=config.oasdiff_path or ctx.settings.oasdiff_path
        )
        if not result.available:
            ctx.notices.append(
                f"Contract analysis unavailable: {result.reason} The built-in comparison was used."
            )
            return
        for operation, items in result.by_operation.items():
            out.classified[page_key(ctx.spec.id, f"{url}#{operation}")] = list(items)

    async def discover(self, ctx: SourceContext, resolved: list[ResolvedTarget]) -> Discovery:
        bundle = await self.fetch_bundle(ctx, resolved)
        return Discovery(artifacts=bundle.artifacts, failures=bundle.failures)

    async def refresh(self, ctx: SourceContext, artifact: DiscoveredPage) -> DiscoveredPage | None:
        return None

    def parse(
        self, ctx: SourceContext, artifact: DiscoveredPage, body: bytes
    ) -> list[PageDocument]:
        return []  # a spec is read whole by fetch_bundle

    def stable_key(self, artifact: DiscoveredPage) -> str:
        return artifact.url_path

    def render_bases(self, ctx: SourceContext) -> tuple[str, str]:
        base = ctx.spec.targets_for("spec")[0]["url"] if ctx.spec.targets_for("spec") else ""
        return base, base

    def diff(self, key: str, previous: dict[str, Any] | None, current: PageDocument):  # type: ignore[no-untyped-def]
        return diff_openapi(key, previous, current)
