from __future__ import annotations

from pathlib import Path

from rich.console import Console
from rich.table import Table

console = Console()


def print_staging_plan(staging_dir: Path, vault_dir: Path, *, limit: int = 40) -> None:
    """Summarize files in the staging directory after a plan (dry) sync."""
    if not staging_dir.exists():
        console.print("[yellow]No staging output — sync may have failed or produced nothing.[/yellow]")
        return

    md_files = sorted(staging_dir.rglob("*.md"))
    other = [p for p in staging_dir.rglob("*") if p.is_file() and p.suffix != ".md"]

    table = Table(title="Vault plan preview (staging → vault)")
    table.add_column("Metric", style="cyan")
    table.add_column("Value")
    table.add_row("Staging", str(staging_dir))
    table.add_row("Target vault", str(vault_dir))
    table.add_row("Markdown files", str(len(md_files)))
    table.add_row("Other files", str(len(other)))
    console.print(table)

    if not md_files:
        return

    console.print("\n[bold]Sample paths (relative to staging):[/bold]")
    for path in md_files[:limit]:
        console.print(f"  {path.relative_to(staging_dir).as_posix()}")
    if len(md_files) > limit:
        console.print(f"  … and {len(md_files) - limit} more markdown files")
    console.print("\n[dim]Re-run without --plan to apply the vault swap.[/dim]")
