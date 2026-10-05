from __future__ import annotations

import asyncio
from typing import Optional

import typer
from rich.console import Console

from tas_sync.config import get_settings
from tas_sync.run import doctor as doctor_run
from tas_sync.run import discover_sources, run_sync
from tas_sync.fetch.client import FetchClient

app = typer.Typer(no_args_is_help=True, add_completion=False)
console = Console()


@app.command()
def doctor() -> None:
    """Validate all configured TOC source IDs."""
    raise typer.Exit(asyncio.run(doctor_run()))


@app.command()
def discover(
    source: Optional[list[str]] = typer.Option(None, "--source", "-s", help="Limit to source id(s)"),
) -> None:
    """List discovered pages (count only)."""

    async def _disc() -> None:
        settings = get_settings()
        client = FetchClient(
            user_agent=settings.user_agent,
            max_concurrency=settings.max_concurrency,
            requests_per_second=settings.requests_per_second,
            max_retries=settings.max_retries,
        )
        try:
            pages = await discover_sources(client, settings, source)
            console.print(f"Discovered {len(pages)} pages")
        finally:
            await client.aclose()

    asyncio.run(_disc())


@app.command("run")
def run_cmd(
    source: Optional[list[str]] = typer.Option(None, "--source", "-s"),
    skip_vault_swap: bool = typer.Option(False, help="Render to staging without swapping vault"),
) -> None:
    """Discover, fetch, parse, diff, and emit the Obsidian vault."""
    code = asyncio.run(run_sync(source_filter=source, skip_vault_swap=skip_vault_swap))
    raise typer.Exit(code)


if __name__ == "__main__":
    app()
