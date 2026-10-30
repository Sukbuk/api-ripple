from __future__ import annotations

import time
from pathlib import Path

from rich.console import Console

console = Console()


def watch_vault(vault_dir: Path, *, debounce_seconds: float = 1.0) -> None:
    """Watch the vault for external edits (Obsidian, etc.) and log changes."""
    try:
        from watchfiles import Change, watch
    except ImportError as exc:
        raise SystemExit(
            "watchfiles is required. Install with: pip install 'apiripple[watch]' or pip install watchfiles"  # noqa: E501
        ) from exc

    if not vault_dir.is_dir():
        raise SystemExit(f"Vault directory does not exist: {vault_dir}")

    console.print(f"[green]Watching[/green] {vault_dir} (Ctrl+C to stop)")
    last_emit: dict[str, float] = {}

    for changes in watch(vault_dir, recursive=True, debounce=int(debounce_seconds * 1000)):
        for change, path in changes:
            if change == Change.deleted and not Path(path).exists():
                kind = "deleted"
            elif change == Change.added:
                kind = "added"
            else:
                kind = "modified"
            now = time.monotonic()
            key = f"{kind}:{path}"
            if now - last_emit.get(key, 0) < debounce_seconds:
                continue
            last_emit[key] = now
            console.print(f"[cyan]{kind}[/cyan] {path}")
            # Future: enqueue note re-index / conflict detection (R2 watcher).
