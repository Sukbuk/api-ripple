from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from apiripple.pipeline.notes import NoteBatch
from apiripple.store.db import Store


class PublishScopeError(RuntimeError):
    """A batch holds files outside the source's own folder; nothing was written."""


@dataclass(frozen=True)
class PublishScope:
    """What one source's publish may touch."""

    source_id: str
    root: str  # folder the source owns, relative to the sink's destination


@dataclass
class PublishResult:
    plan_summary: dict[str, int] = field(default_factory=dict)
    stats: dict[str, int] = field(default_factory=dict)
    shared_written: int = 0
    backup_dir: str | None = None


@runtime_checkable
class Sink(Protocol):
    kind: str

    def plan(
        self,
        batch: NoteBatch,
        destination: Path,
        store: Store,
        scope: PublishScope,
        *,
        seen_ids: set[str],
        confirmed_missing: set[str] | None,
    ) -> Any: ...

    def apply(
        self,
        plan: Any,
        batch: NoteBatch,
        destination: Path,
        store: Store,
        scope: PublishScope,
        *,
        run_id: int,
        backup_root: Path,
    ) -> PublishResult: ...
