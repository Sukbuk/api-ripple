from __future__ import annotations

from dataclasses import dataclass, field

from apiripple.diff.engine import PageChangeSet


@dataclass
class RunStats:
    pages_discovered: int = 0
    pages_total: int = 0
    pages_ok: int = 0
    pages_not_modified: int = 0
    pages_failed: int = 0
    discovery_failures: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    page_changes: list[PageChangeSet] = field(default_factory=list)
    moc_links: dict[str, list[str]] = field(default_factory=dict)
    synced_page_ids: set[str] = field(default_factory=set)

    @property
    def success_ratio(self) -> float:
        if self.pages_discovered == 0:
            return 0.0
        return (self.pages_ok + self.pages_not_modified) / self.pages_discovered
