from __future__ import annotations

from pathlib import Path
from typing import Any

from apiripple.store.db import Store
from apiripple.vault.emit import atomic_swap_staging


class ObsidianVaultSink:
    kind = "obsidian_vault"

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
    ) -> Any:
        return atomic_swap_staging(
            staging_dir,
            vault_dir,
            success_ratio=success_ratio,
            threshold=threshold,
            aps_subdirs=aps_subdirs,
            store=store,
            run_id=run_id,
            seen_page_ids=seen_page_ids,
            discovery_complete=discovery_complete,
            scope_source_ids=scope_source_ids,
            plan_only=plan_only,
        )
