from __future__ import annotations

import asyncio
import os
from collections.abc import Callable
from typing import Any

from rich.console import Console

from apiripple.config import Settings, get_settings, load_sources
from apiripple.fetch.client import FetchClient
from apiripple.pipeline.preflight import LegacyDocumentsError, require_documents_for_known_pages
from apiripple.pipeline.source_run import EMPTY_SDK, RunOptions, SourceRunResult, run_source
from apiripple.registry.importer import import_aps_sources
from apiripple.registry.repo import RegistryError, RegistryRepo
from apiripple.registry.spec import eligible_source_ids
from apiripple.sources.scope import SourceScope
from apiripple.store.db import Store
from apiripple.sync_lock import SourceBusyError, foreign_sync_lock

console = Console()


def _sdk_summary(settings: Settings) -> dict[str, Any] | None:
    """APS hook (opt-in): SDK releases, package versions and OpenAPI file digests."""
    if not settings.aps_sdk_tracking:
        return None
    from apiripple.sdk.tracker import (
        SdkTracker,
        fetch_openapi_file_digests,
        load_openapi_state,
        save_openapi_state,
    )

    summary: dict[str, Any] = {**EMPTY_SDK}
    try:
        tracker = SdkTracker(github_token=settings.github_token)
        summary["releases"] = tracker.fetch_recent_releases()
        summary["package_versions"] = tracker.fetch_package_versions()
        state_path = settings.resolved_data_dir() / "openapi_digests.json"
        current = fetch_openapi_file_digests(tracker)
        summary["openapi_changes"] = tracker.summarize_openapi_changes(
            load_openapi_state(state_path), current
        )
        if current:
            save_openapi_state(state_path, current)
    except Exception as exc:  # noqa: BLE001
        console.print(f"[yellow]SDK digest skipped: {str(exc)[:200]}[/yellow]")
    return summary


class SyncService:
    """Runs each eligible source as its own run: own lock, own publish, own result."""

    async def run(
        self,
        *,
        settings: Settings | None = None,
        source_filter: list[str] | None = None,
        sync_scope: SourceScope | None = None,
        skip_vault_swap: bool = False,
        progress_callback: Callable[[int, int, str], None] | None = None,
        job_id: int | None = None,
        reporter: Any | None = None,
        fetch_client: FetchClient | None = None,
        trigger: str = "manual",
        plan_only: bool = False,
    ) -> int:
        settings = settings or get_settings()
        from apiripple.path_safety import ensure_path_owned

        ensure_path_owned(settings.resolved_data_dir())
        ensure_path_owned(settings.resolved_vault_dir())
        settings.resolved_data_dir().mkdir(parents=True, exist_ok=True)

        store = Store(settings.db_path())
        store.init_schema()
        try:
            require_documents_for_known_pages(store)
        except LegacyDocumentsError as exc:
            console.print(f"[red]Cannot start sync: {exc}[/red]")
            return 2
        busy = foreign_sync_lock(store, os.getpid())
        if busy:
            console.print(f"[red]Cannot start sync: {busy}[/red]")
            return 2

        # The registry is the source of truth; the first run of a fresh install imports the YAML.
        import_aps_sources(store, load_sources(settings))
        repo = RegistryRepo(store)
        ids = eligible_source_ids(repo, source_filter)
        if not ids:
            console.print("[yellow]No eligible sources to run.[/yellow]")
            return 1

        # The SDK hook belongs to APS: a run with no APS source makes no request to GitHub or npm.
        kinds = {s["adapter"] for s in (repo.get_source(i) for i in ids) if s}
        sdk = _sdk_summary(settings) if "aps_toc" in kinds else None
        gate = asyncio.Semaphore(settings.max_concurrent_sources)
        results: list[SourceRunResult] = []
        skipped: list[tuple[str, str]] = []

        multi_progress = None
        if job_id is not None:
            from apiripple.web.sync_progress import MultiSourceSyncProgress

            multi_progress = MultiSourceSyncProgress(store, job_id, reporter)
            multi_progress.begin(ids)

        def _page_progress(done: int, total: int, message: str) -> None:
            if multi_progress is not None:
                multi_progress.on_source_pages(message, done, total)
            if progress_callback is not None:
                progress_callback(done, total, message)

        async def one(index: int, source_id: str) -> None:
            async with gate:
                if reporter:
                    reporter.check_cancel()
                opts = RunOptions(
                    trigger=trigger,
                    sync_scope=sync_scope,
                    publish=not skip_vault_swap,
                    plan_only=plan_only,
                    job_id=job_id,
                    reporter=reporter,
                    progress_callback=_page_progress,
                    fetch_client=fetch_client,
                    sdk_summary=sdk,
                    position=(index, len(ids)),
                )
                try:
                    results.append(await run_source(store, settings, source_id, opts))
                except SourceBusyError as exc:
                    skipped.append((source_id, f"SOURCE_BUSY (run {exc.active_run_id})"))
                    console.print(f"[yellow]{source_id}: already running, skipped[/yellow]")
                except RegistryError as exc:
                    skipped.append((source_id, str(exc)))
                    console.print(f"[yellow]{source_id}: skipped: {exc}[/yellow]")
                except Exception as exc:  # noqa: BLE001 - one source must not stop the others
                    if type(exc).__name__ == "JobCancelled":
                        raise
                    results.append(
                        SourceRunResult(source_id, None, "failed", 1, reason=str(exc)[:200])
                    )
                    console.print(f"[red]{source_id}: run failed: {exc}[/red]")
                finally:
                    if multi_progress is not None:
                        multi_progress.on_source_finished(source_id)

        await asyncio.gather(*[one(i, sid) for i, sid in enumerate(ids)])

        if not results:
            return 2 if skipped else 1
        if any(r.published for r in results):
            self._derived_outputs(store, settings, reporter)
        console.print(
            f"Done: {len(results)} source(s) run, {sum(r.published for r in results)} published, "
            f"{len(skipped)} skipped"
        )
        return 0 if all(r.exit_code == 0 for r in results) else 1

    @staticmethod
    def _derived_outputs(store: Store, settings: Settings, reporter: Any | None) -> None:
        """Graph rebuild after publish. A failure is recorded and retried; notes stay as written."""
        if not settings.graph_rebuild_after_run:
            return
        try:
            from apiripple.ontology.project import rebuild_graph

            if reporter:
                reporter.phase("graph", index=0, count=1, label="Graph rebuild", unit="step")
            rebuild_graph(settings, reporter=reporter, push_neo4j=False)
            store.delete_app_state("derived_pending")
        except Exception as exc:  # noqa: BLE001
            from apiripple.store.db import utc_now_iso

            store.set_app_state("derived_pending", {"graph": str(exc)[:200], "at": utc_now_iso()})
            console.print(f"[yellow]Graph rebuild failed, will retry: {exc}[/yellow]")
