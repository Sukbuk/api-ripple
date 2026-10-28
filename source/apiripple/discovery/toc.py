from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from apiripple.discovery.portal_url import build_portal_url


@dataclass
class TocMeta:
    source_id: str
    api_name: str
    api_title: str
    doc_version: str
    url_path: str


@dataclass
class DiscoveredPage:
    source_id: str
    api_name: str
    api_title: str
    doc_version: str
    display_name: str
    url_path: str
    cdn_source: str
    portal_url: str
    breadcrumb: list[str] = field(default_factory=list)
    url_path_chain: list[str | None] = field(default_factory=list)
    is_changelog: bool = False


def parse_toc_meta(source_id: str, toc: dict[str, Any], source_title: str) -> TocMeta:
    return TocMeta(
        source_id=source_id,
        api_name=toc.get("url_path") or source_id.split("_")[0],
        api_title=toc.get("api_name") or source_title,
        doc_version=toc.get("doc_version") or "v1",
        url_path=toc.get("url_path") or "",
    )


def walk_toc(
    node: dict[str, Any],
    meta: TocMeta,
    portal_base: str,
    chain: list[str | None] | None = None,
    breadcrumb: list[str] | None = None,
) -> list[DiscoveredPage]:
    chain = list(chain or [])
    breadcrumb = list(breadcrumb or [])
    display = node.get("display_name") or ""
    url_path = node.get("url_path")
    if url_path is not None:
        chain.append(url_path)
    if display:
        breadcrumb.append(display)

    pages: list[DiscoveredPage] = []
    source = node.get("source")
    if source:
        portal = build_portal_url(portal_base, chain, meta.doc_version)
        leaf_path = url_path or display
        is_changelog = "change_history" in str(source) or "changelog" in str(source).lower()
        pages.append(
            DiscoveredPage(
                source_id=meta.source_id,
                api_name=meta.url_path or meta.api_name,
                api_title=meta.api_title,
                doc_version=meta.doc_version,
                display_name=display or leaf_path,
                url_path=leaf_path,
                cdn_source=source,
                portal_url=portal,
                breadcrumb=breadcrumb.copy(),
                url_path_chain=chain.copy(),
                is_changelog=is_changelog,
            )
        )

    for child in node.get("children") or []:
        pages.extend(walk_toc(child, meta, portal_base, chain, breadcrumb))

    return pages


def discover_from_toc_json(
    source_id: str,
    source_title: str,
    portal_base: str,
    toc: dict[str, Any],
) -> list[DiscoveredPage]:
    meta = parse_toc_meta(source_id, toc, source_title)
    pages: list[DiscoveredPage] = []
    for child in toc.get("children") or []:
        pages.extend(walk_toc(child, meta, portal_base, [meta.url_path], []))
    return pages
