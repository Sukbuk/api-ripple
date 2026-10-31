from __future__ import annotations

from collections.abc import Callable
from typing import Any

from rich.console import Console

from apiripple.config import Settings, enabled_sources, get_settings, load_sources
from apiripple.fetch.client import FetchClient, fetch_json
from apiripple.fetch.policy import FetchPolicy
from apiripple.pipeline.discover import discover_sources
from apiripple.pipeline.stats import RunStats
from apiripple.pipeline.sync_service import SyncService
from apiripple.sources.scope import SourceScope

console = Console()

__all__ = ["RunStats", "discover_sources", "run_sync", "doctor", "SyncService"]


async def run_sync(
    *,
    settings: Settings | None = None,
    source_filter: list[str] | None = None,
    sync_scope: SourceScope | dict | None = None,
    skip_vault_swap: bool = False,
    progress_callback: Callable[[int, int, str], None] | None = None,
    job_id: int | None = None,
    reporter: Any | None = None,
    fetch_client: FetchClient | None = None,
    trigger: str = "manual",
    plan_only: bool = False,
) -> int:
    scope_obj: SourceScope | None = None
    if isinstance(sync_scope, dict):
        scope_obj = SourceScope.from_json(sync_scope)
    elif sync_scope is not None:
        scope_obj = sync_scope
    return await SyncService().run(
        settings=settings,
        source_filter=source_filter,
        sync_scope=scope_obj,
        skip_vault_swap=skip_vault_swap,
        progress_callback=progress_callback,
        job_id=job_id,
        reporter=reporter,
        fetch_client=fetch_client,
        trigger=trigger,
        plan_only=plan_only,
    )


async def doctor(settings: Settings | None = None) -> int:
    settings = settings or get_settings()
    sf = load_sources(settings)
    client = FetchClient(
        user_agent=settings.user_agent,
        max_concurrency=4,
        requests_per_second=2.0,
        max_retries=2,
        policy=FetchPolicy.from_settings(settings),
    )
    failures = 0
    try:
        for src in enabled_sources(settings):
            url = f"{sf.toc_base_url}/{src.id}.json"
            status, _, err = await fetch_json(client, url)
            if err or status != 200:
                console.print(f"[red]FAIL[/red] {src.id}: {err or status}")
                failures += 1
            else:
                console.print(f"[green]OK[/green] {src.id}")
    finally:
        await client.aclose()
    return 1 if failures else 0
