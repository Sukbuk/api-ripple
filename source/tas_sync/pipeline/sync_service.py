from __future__ import annotations

from typing import Any

from tas_sync.config import Settings
from tas_sync.fetch.client import FetchClient


class SyncService:
    """Orchestrates discover → fetch → parse → version → vault (plan v2 §5)."""

    async def run(
        self,
        *,
        settings: Settings | None = None,
        source_filter: list[str] | None = None,
        skip_vault_swap: bool = False,
        progress_callback: Any = None,
        job_id: int | None = None,
        reporter: Any = None,
        fetch_client: FetchClient | None = None,
    ) -> int:
        from tas_sync.run import run_sync

        return await run_sync(
            settings=settings,
            source_filter=source_filter,
            skip_vault_swap=skip_vault_swap,
            progress_callback=progress_callback,
            job_id=job_id,
            reporter=reporter,
            fetch_client=fetch_client,
        )
