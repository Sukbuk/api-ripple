from __future__ import annotations

import asyncio
import shutil
from datetime import UTC, datetime
from pathlib import Path

from rich.table import Table

from apiripple.config import Settings, get_settings
from apiripple.console_io import cli_console
from apiripple.migrate.verify import repair_metrics
from apiripple.pipeline.reparse import reparse_all
from apiripple.run import run_sync
from apiripple.store.db import Store
from apiripple.vault.indexer import reindex_vault_all

console = cli_console()


def _backup(settings: Settings, backups: Path) -> tuple[Path, Path | None]:
    backups.mkdir(parents=True, exist_ok=True)
    db_dst = backups / "state.db"
    shutil.copy2(settings.db_path(), db_dst)
    vault = settings.resolved_vault_dir()
    vault_dst: Path | None = None
    if vault.is_dir():
        vault_dst = backups / "vault"
        shutil.copytree(vault, vault_dst, dirs_exist_ok=True)
    return db_dst, vault_dst


def _print_metrics(title: str, metrics: dict[str, int | float]) -> None:
    table = Table(title=title)
    table.add_column("Metric")
    table.add_column("Value")
    for key, value in metrics.items():
        table.add_row(key, str(value))
    console.print(table)


def run_migration_v3(
    *,
    dry_run: bool = True,
    reparse_limit: int | None = None,
    run_sync_after: bool = False,
    reindex: bool = False,
) -> int:
    """
    M2 repair: scan → backup → reparse → (optional) full sync → reindex → verify.
    """
    settings = get_settings()
    store = Store(settings.db_path())
    store.init_schema()
    vault = settings.resolved_vault_dir()

    before = repair_metrics(store, vault)
    _print_metrics("migrate v3 — before", before)

    if dry_run:
        console.print("[yellow]Dry run — no backup, reparse, sync, or reindex.[/yellow]")
        console.print(
            "Apply: [bold]apiripple migrate v3 --apply --sync --reindex[/bold] "
            "(after reviewing counts above)."
        )
        return 0

    if not settings.db_path().is_file():
        console.print("[red]No database found[/red]")
        return 1

    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    backups = settings.resolved_data_dir() / "backups" / f"migrate-v3-{stamp}"
    db_bak, vault_bak = _backup(settings, backups)
    console.print(f"Backed up DB → {db_bak}")
    if vault_bak:
        console.print(f"Backed up vault → {vault_bak}")

    code = reparse_all(settings, limit=reparse_limit, dry_run=False)
    if code != 0:
        console.print("[red]Reparse finished with errors. Fix before sync.[/red]")
        return code

    if run_sync_after:
        console.print("[cyan]Running full sync (render + vault adopt)…[/cyan]")
        sync_code = asyncio.run(run_sync(settings=settings))
        if sync_code != 0:
            console.print(f"[red]Sync exited with code {sync_code}[/red]")
            return sync_code

    if reindex:
        console.print("[cyan]Reindexing vault notes…[/cyan]")
        n = reindex_vault_all(store, vault)
        console.print(f"Indexed {n} notes.")

    after = repair_metrics(store, vault)
    _print_metrics("migrate v3 — after", after)

    if after.get("empty_body_pct", 100) > 0.5:
        console.print(
            "[yellow]Empty generated bodies still above 0.5% — review remaining pages.[/yellow]"
        )
    else:
        console.print("[green]Repair verification within M2 empty-body target (≤0.5%).[/green]")

    return 0
