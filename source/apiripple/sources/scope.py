from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from apiripple.discovery.toc import DiscoveredPage


@dataclass
class SourceScope:
    """Filter which discovered pages belong to a sync job."""

    mode: str = "whole"  # whole | subtree | pages
    include_prefixes: list[str] = field(default_factory=list)
    exclude_prefixes: list[str] = field(default_factory=list)
    page_url_paths: list[str] = field(default_factory=list)

    @classmethod
    def from_json(cls, data: dict[str, Any] | None) -> SourceScope | None:
        if not data:
            return None
        return cls(
            mode=str(data.get("mode") or "whole"),
            include_prefixes=list(data.get("include_prefixes") or []),
            exclude_prefixes=list(data.get("exclude_prefixes") or []),
            page_url_paths=list(data.get("page_url_paths") or []),
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "include_prefixes": self.include_prefixes,
            "exclude_prefixes": self.exclude_prefixes,
            "page_url_paths": self.page_url_paths,
        }


def _chain_key(page: DiscoveredPage) -> str:
    parts = [p for p in page.url_path_chain if p]
    if page.url_path and (not parts or parts[-1] != page.url_path):
        if page.url_path not in parts:
            parts.append(page.url_path)
    return "/".join(parts)


def page_matches_scope(page: DiscoveredPage, scope: SourceScope | None) -> bool:
    if scope is None or scope.mode == "whole":
        return True
    key = _chain_key(page)
    for ex in scope.exclude_prefixes:
        ex_norm = ex.strip("/")
        if ex_norm and (key == ex_norm or key.startswith(ex_norm + "/")):
            return False
    if scope.mode == "pages":
        allowed = set(scope.page_url_paths)
        return page.url_path in allowed or key in allowed
    if scope.mode == "subtree":
        if not scope.include_prefixes:
            return True
        for inc in scope.include_prefixes:
            inc_norm = inc.strip("/")
            if inc_norm and (key == inc_norm or key.startswith(inc_norm + "/")):
                return True
        return False
    return True


def filter_discovered_pages(
    pages: list[DiscoveredPage],
    *,
    source_ids: set[str] | None,
    scope: SourceScope | None,
) -> list[DiscoveredPage]:
    out: list[DiscoveredPage] = []
    for page in pages:
        if source_ids and page.source_id not in source_ids:
            continue
        if not page_matches_scope(page, scope):
            continue
        out.append(page)
    return out
