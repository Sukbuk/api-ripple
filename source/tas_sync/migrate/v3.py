from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path

from rich.console import Console
from rich.table import Table

from tas_sync.config import Settings, get_settings
from tas_sync.pipeline.reparse import reparse_all
from tas_sync.store.db import Store
from tas_sync.vault.regions import parse_note

console = Console()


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


def _vault_scan(vault: Path) -> dict[str, int]:
    total = 0
    missing_page_id = 0
    missing_markers = 0
    for path in vault.rglob("*.md"):
        if path.name.startswith(".") or ".trash" in path.parts:
            continue
        if not str(path.relative_to(vault)).startswith("APS/"):
            continue
        total += 1
        text = path.read_text(encoding="utf-8", errors="replace")
        parsed = parse_note(text)
        if not parsed.frontmatter.get("page_id"):
            missing_page_id += 1
        if not parsed.has_markers:
            missing_markers += 1
    return {
        "aps_notes": total,
        "missing_page_id": missing_page_id,
        "missing_markers": missing_markers,
    }


def run_migration_v3(*, dry_run: bool = True, reparse_limit: int | None = None) -> int:
    """
    M2 repair orchestration: backup → scan → (optional) fixed reparse.
    Full vault adopt/sync is run separately after reviewing the dry-run report.
    """
    settings = get_settings()
    store = Store(settings.db_path())
    store.init_schema()
    vault = settings.resolved_vault_dir()

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backups = settings.resolved_data_dir() / "backups" / f"migrate-v3-{stamp}"

    scan = _vault_scan(vault) if vault.is_dir() else {"aps_notes": 0, "missing_page_id": 0, "missing_markers": 0}
    with store.connect() as conn:
        manifest = conn.execute("SELECT COUNT(*) AS n FROM vault_manifest").fetchone()["n"]
        registry = conn.execute("SELECT COUNT(*) AS n FROM page_registry").fetchone()["n"]

    table = Table(title="migrate v3 dry-run")
    table.add_column("Metric")
    table.add_column("Value")
    table.add_row("APS notes", str(scan["aps_notes"]))
    table.add_row("Missing page_id frontmatter", str(scan["missing_page_id"]))
    table.add_row("Missing tas-sync markers", str(scan["missing_markers"]))
    table.add_row("vault_manifest rows", str(manifest))
    table.add_row("page_registry rows", str(registry))
    console.print(table)

    if dry_run:
        console.print("[yellow]Dry run — no backup, reparse, or vault writes.[/yellow]")
        console.print("Next: `tas-sync migrate v3 --apply` then a full sync to adopt notes.")
        return 0

    if not settings.db_path().is_file():
        console.print("[red]No database found[/red]")
        return 1

    db_bak, vault_bak = _backup(settings, backups)
    console.print(f"Backed up DB → {db_bak}")
    if vault_bak:
        console.print(f"Backed up vault → {vault_bak}")

    code = reparse_all(settings, limit=reparse_limit, dry_run=False)
    if code != 0:
        console.print("[red]Reparse finished with errors (partial). Review logs before syncing.[/red]")
        return code

    console.print("[green]Reparse complete.[/green] Run a full sync to render and adopt vault notes.")
    return 0
