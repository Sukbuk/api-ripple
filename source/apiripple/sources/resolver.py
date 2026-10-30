from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

from apiripple.config import Settings, load_sources
from apiripple.discovery.toc import DiscoveredPage, discover_from_toc_json, parse_toc_meta
from apiripple.sources.scope import SourceScope

_PORTAL_DOCS_RE = re.compile(
    r"(?:https?://)?(?:developer\.api\.autodesk\.com|aps\.autodesk\.com)/en/docs/([^/?#]+)/([^/?#]+)(?:/([^?#]*))?",
    re.IGNORECASE,
)
_TOC_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$", re.IGNORECASE)


@dataclass
class ResolvedTarget:
    source_id: str
    title: str
    scope_kind: str  # source | subtree | page
    node_path: list[str]
    page_count: int
    preview: list[dict[str, str]]
    scope: SourceScope
    pages: list[DiscoveredPage] = field(default_factory=list)


def _source_id_candidates(api_slug: str, version: str, known_ids: set[str]) -> list[str]:
    version = version.lower()
    api_slug = api_slug.lower()
    candidates = [
        f"{api_slug}_{version}",
        f"{api_slug}-{version}",
        f"{api_slug}_{version.replace('.', '_')}",
    ]
    out: list[str] = []
    for c in candidates:
        if c in known_ids and c not in out:
            out.append(c)
    for kid in sorted(known_ids):
        if kid.startswith(api_slug) and version in kid and kid not in out:
            out.append(kid)
    for c in candidates:
        if c not in out:
            out.append(c)
    return out


def _find_toc_node(
    toc: dict[str, Any],
    meta_api_path: str,
    segments: list[str],
) -> tuple[dict[str, Any] | None, list[str]]:
    """Return (node, path_chain) for deepest match along url_path segments."""
    root_path = [meta_api_path] if meta_api_path else []
    current_nodes = list(toc.get("children") or [])
    chain = list(root_path)
    matched_node: dict[str, Any] | None = None
    for seg in segments:
        seg_lower = seg.lower()
        found = None
        for child in current_nodes:
            up = str(child.get("url_path") or "").lower()
            if up == seg_lower or str(child.get("display_name") or "").lower() == seg_lower:
                found = child
                break
        if not found:
            break
        matched_node = found
        up = found.get("url_path")
        if up:
            chain.append(str(up))
        current_nodes = list(found.get("children") or [])
    return matched_node, chain


def _collect_pages_under(
    node: dict[str, Any] | None,
    toc: dict[str, Any],
    source_id: str,
    source_title: str,
    portal_base: str,
) -> list[DiscoveredPage]:
    if node is None:
        return discover_from_toc_json(source_id, source_title, portal_base, toc)
    pages: list[DiscoveredPage] = []
    meta = parse_toc_meta(source_id, toc, source_title)

    def walk(n: dict[str, Any], chain: list[str | None], crumbs: list[str]) -> None:
        from apiripple.discovery.toc import walk_toc

        pages.extend(walk_toc(n, meta, portal_base, chain, crumbs))

    url_path = node.get("url_path")
    display = node.get("display_name") or ""
    chain: list[str | None] = [meta.url_path]
    crumbs: list[str] = []
    if url_path:
        chain.append(str(url_path))
    if display:
        crumbs.append(str(display))
    if node.get("source"):
        from apiripple.discovery.portal_url import build_portal_url

        portal = build_portal_url(portal_base, chain, meta.doc_version)
        pages.append(
            DiscoveredPage(
                source_id=source_id,
                api_name=meta.url_path or meta.api_name,
                api_title=meta.api_title,
                doc_version=meta.doc_version,
                display_name=display or str(url_path),
                url_path=str(url_path or display),
                cdn_source=str(node["source"]),
                portal_url=portal,
                breadcrumb=crumbs.copy(),
                url_path_chain=chain.copy(),
            )
        )
    for child in node.get("children") or []:
        walk(child, chain.copy(), crumbs.copy())
    return pages


class TargetResolver:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings
        self._sf = load_sources(settings)

    def resolve(
        self,
        raw: str,
        *,
        toc_json: dict[str, Any] | None = None,
        source_id: str | None = None,
        source_title: str | None = None,
    ) -> ResolvedTarget | None:
        text = raw.strip()
        known_ids = {s.id for s in self._sf.sources}

        if _TOC_ID_RE.fullmatch(text):
            sid = text.lower()
            return self._resolve_source(sid, source_title or sid, toc_json)

        portal = _PORTAL_DOCS_RE.search(text)
        if portal:
            api_slug, version, rest = portal.group(1), portal.group(2), portal.group(3) or ""
            segments = [s for s in rest.split("/") if s]
            for sid in _source_id_candidates(api_slug, version, known_ids):
                resolved = self._resolve_portal(
                    sid,
                    segments,
                    toc_json=toc_json,
                    source_title=source_title,
                )
                if resolved:
                    return resolved
            return None

        parsed = urlparse(text)
        if parsed.path and self._sf.page_base_url.rstrip("/") in text:
            suffix = parsed.path.lstrip("/")
            for src in self._sf.sources:
                pages = (
                    discover_from_toc_json(src.id, src.title, self._sf.portal_base_url, toc_json)
                    if toc_json and src.id == source_id
                    else []
                )
                if not pages and source_id == src.id and toc_json:
                    pages = discover_from_toc_json(
                        src.id, src.title, self._sf.portal_base_url, toc_json
                    )
                for p in pages:
                    if suffix in p.cdn_source or p.cdn_source.endswith(suffix):
                        return ResolvedTarget(
                            source_id=src.id,
                            title=src.title,
                            scope_kind="page",
                            node_path=[x for x in p.url_path_chain if x],
                            page_count=1,
                            preview=[
                                {
                                    "display_name": p.display_name,
                                    "portal_url": p.portal_url,
                                    "url_path": p.url_path,
                                }
                            ],
                            scope=SourceScope(mode="pages", page_url_paths=[p.url_path]),
                            pages=[p],
                        )
        return None

    def _resolve_source(
        self,
        source_id: str,
        title: str,
        toc_json: dict[str, Any] | None,
    ) -> ResolvedTarget | None:
        if not toc_json:
            return ResolvedTarget(
                source_id=source_id,
                title=title,
                scope_kind="source",
                node_path=[],
                page_count=0,
                preview=[],
                scope=SourceScope(mode="whole"),
            )
        pages = discover_from_toc_json(
            source_id, title, self._sf.portal_base_url, toc_json
        )
        return ResolvedTarget(
            source_id=source_id,
            title=title,
            scope_kind="source",
            node_path=[toc_json.get("url_path") or ""],
            page_count=len(pages),
            preview=_preview_pages(pages),
            scope=SourceScope(mode="whole"),
            pages=pages,
        )

    def _resolve_portal(
        self,
        source_id: str,
        segments: list[str],
        *,
        toc_json: dict[str, Any] | None,
        source_title: str | None,
    ) -> ResolvedTarget | None:
        if not toc_json:
            return None
        src = next((s for s in self._sf.sources if s.id == source_id), None)
        title = source_title or (src.title if src else source_id)
        meta_path = str(toc_json.get("url_path") or source_id.split("_")[0])
        node, chain = _find_toc_node(toc_json, meta_path, segments)
        if node is None and segments:
            return None
        pages = _collect_pages_under(node, toc_json, source_id, title, self._sf.portal_base_url)
        if not pages:
            return None
        if node and node.get("source"):
            kind = "page"
            scope = SourceScope(mode="pages", page_url_paths=[pages[0].url_path])
        elif segments:
            kind = "subtree"
            prefix = "/".join([p for p in chain if p])
            scope = SourceScope(mode="subtree", include_prefixes=[prefix])
        else:
            kind = "source"
            scope = SourceScope(mode="whole")
        return ResolvedTarget(
            source_id=source_id,
            title=title,
            scope_kind=kind,
            node_path=[p for p in chain if p],
            page_count=len(pages),
            preview=_preview_pages(pages),
            scope=scope,
            pages=pages,
        )


def _preview_pages(pages: list[DiscoveredPage], limit: int = 10) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for p in pages[:limit]:
        out.append(
            {
                "display_name": p.display_name,
                "portal_url": p.portal_url,
                "url_path": p.url_path,
            }
        )
    return out
