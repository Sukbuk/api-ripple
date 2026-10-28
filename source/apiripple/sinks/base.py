from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from apiripple.store.db import Store


@runtime_checkable
class Sink(Protocol):
    kind: str

    def apply_staging(
        self,
        staging_dir: Path,
        vault_dir: Path,
        store: Store,
        *,
        success_ratio: float,
        threshold: float,
        run_id: int | None = None,
        seen_page_ids: set[str] | None = None,
        discovery_complete: bool = False,
        scope_source_ids: set[str] | None = None,
        aps_subdirs: set[str] | None = None,
        plan_only: bool = False,
    ) -> Any: ...
