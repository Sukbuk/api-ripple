from __future__ import annotations

from pathlib import Path

from apiripple.pipeline.notes import NoteBatch
from apiripple.sinks.base import PublishResult, PublishScope, PublishScopeError
from apiripple.store.db import Store
from apiripple.vault.publish_backup import PublishBackup
from apiripple.vault.writer import VaultPlan, apply_plan, apply_shared_files, build_plan


class ObsidianVaultSink:
    """Writes one source's notes into an Obsidian vault, inside that source's folder only."""

    kind = "obsidian_vault"

    def plan(
        self,
        batch: NoteBatch,
        destination: Path,
        store: Store,
        scope: PublishScope,
        *,
        seen_ids: set[str],
        confirmed_missing: set[str] | None,
    ) -> VaultPlan:
        plan = build_plan(
            batch,
            destination,
            store,
            seen_page_ids=seen_ids,
            discovery_complete=False,
            scope_source_ids={scope.source_id},
            scope_prefix=scope.root,
            confirmed_missing=confirmed_missing,
        )
        if plan.rejected:
            sample = ", ".join(plan.rejected[:3])
            raise PublishScopeError(
                f"{len(plan.rejected)} note(s) fall outside {scope.root}/: {sample}"
            )
        return plan

    def apply(
        self,
        plan: VaultPlan,
        batch: NoteBatch,
        destination: Path,
        store: Store,
        scope: PublishScope,
        *,
        run_id: int,
        backup_root: Path,
    ) -> PublishResult:
        backup = PublishBackup(destination, store, backup_root)
        try:
            stats = apply_plan(plan, batch, destination, store, run_id=run_id, backup=backup)
            shared = apply_shared_files(batch, destination, backup=backup)
        except BaseException:
            backup.rollback()
            raise
        backup.commit()
        return PublishResult(
            plan_summary=plan.summary(),
            stats=stats,
            shared_written=shared,
            backup_dir=str(backup_root),
        )
