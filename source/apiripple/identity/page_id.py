from __future__ import annotations

import logging

from apiripple.discovery.toc import DiscoveredPage

log = logging.getLogger(__name__)


def url_path_chain(page: DiscoveredPage) -> list[str]:
    parts = [p for p in page.url_path_chain if p]
    if parts:
        return parts
    if page.url_path:
        return [page.url_path]
    return [page.display_name] if page.display_name else ["untitled"]


def compute_page_id(page: DiscoveredPage, *, disambiguator: int | None = None) -> str:
    """Stable page identity: ``{source_id}:{url_path/chain}`` (see plan v2 §4)."""
    chain = "/".join(url_path_chain(page))
    pid = f"{page.source_id}:{chain}"
    if disambiguator is not None and disambiguator > 0:
        pid = f"{pid}@{disambiguator}"
    return pid


def assign_page_ids(pages: list[DiscoveredPage]) -> dict[str, str]:
    """Return map cdn_source → page_id; suffix duplicates with @N (order-independent)."""
    seen: dict[str, int] = {}
    out: dict[str, str] = {}
    ordered = sorted(pages, key=lambda p: (p.source_id, p.cdn_source, p.url_path))
    for page in ordered:
        base = compute_page_id(page)
        count = seen.get(base, 0)
        pid = compute_page_id(page, disambiguator=count if count else None)
        if count:
            log.warning("Duplicate page_id base %s; using %s", base, pid)
        seen[base] = count + 1
        out[page.cdn_source] = pid
    return out
