from __future__ import annotations

from rich.console import Console
from rich.table import Table

from apiripple.vault.writer import VaultPlan

console = Console()


def print_publish_plan(source_id: str, plan: VaultPlan, *, limit: int = 40) -> None:
    """Summarize what a publish would write for one source (``run --plan``)."""
    summary = plan.summary()
    table = Table(title=f"Vault plan preview: {source_id}")
    table.add_column("Action", style="cyan")
    table.add_column("Notes")
    for action in ("write", "move", "conflict", "archive", "skip"):
        table.add_row(action, str(summary.get(action, 0)))
    console.print(table)
    shown = [i for i in plan.items if i.action.value != "skip"][:limit]
    for item in shown:
        console.print(f"  {item.action.value:<8} {item.note_path}")
    remaining = len(plan.items) - len(shown) - summary.get("skip", 0)
    if remaining > 0:
        console.print(f"  … and {remaining} more")
