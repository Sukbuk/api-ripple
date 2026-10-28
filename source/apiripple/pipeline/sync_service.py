from __future__ import annotations

import asyncio
import os
import shutil
from datetime import date
from pathlib import Path
from typing import Any, Callable

from rich.console import Console
from rich.progress import Progress

from apiripple.config import Settings, enabled_sources, get_settings, load_sources
from apiripple.fetch.client import FetchClient
from apiripple.fetch.policy import FetchPolicy
from apiripple.identity.page_id import assign_page_ids
from apiripple.pipeline.page import process_page as _process_page
from apiripple.pipeline.stats import RunStats
from apiripple.render.markdown import render_digest_markdown, render_moc_markdown, write_digest_json
from apiripple.sdk.tracker import (
    SdkTracker,
    fetch_openapi_file_digests,
    load_openapi_state,
    save_openapi_state,
)
from apiripple.pipeline.preflight import LegacyDocumentsError, require_documents_for_known_pages
from apiripple.sources.scope import SourceScope
from apiripple.store.db import Store
from apiripple.sync_lock import release_sync_lock, try_acquire_sync_lock
from apiripple.vault.emit import (
    _sanitize_segment,
    ensure_dashboard_templates,
    write_moc,
)
from apiripple.vault.scope import aps_folder_names_for_source_filter

console = Console()


def _vault_archive_allowed(
    *,
    discovery_failures: bool,
    pages_failed: int,
    source_filter: list[str] | None,
    sync_scope: SourceScope | None,
) -> bool:
    """Archive missing tool notes only on full or whole-source syncs (VAULT-2)."""
    if discovery_failures or pages_failed != 0:
        return False
    if sync_scope is not None:
        if sync_scope.mode != "whole":
            return False
        if sync_scope.include_prefixes or sync_scope.exclude_prefixes or sync_scope.page_url_paths:
            return False
    if source_filter is None and sync_scope is None:
        return True
    if source_filter is not None and sync_scope is None:
        return True
    if source_filter is not None and sync_scope is not None and sync_scope.mode == "whole":
        return True
    return False


def _copy_dashboards(src: Path, dest: Path) -> None:
    if not src.exists():
        return
    dest.mkdir(parents=True, exist_ok=True)
    for item in src.glob("*.md"):
        shutil.copy2(item, dest / item.name)


class SyncService:
    """Orchestrates discover → fetch → parse → version → vault (plan v2 §5)."""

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
    ) -> int:
        settings = settings or get_settings()
        from apiripple.path_safety import ensure_path_owned

        ensure_path_owned(settings.resolved_data_dir())
        ensure_path_owned(settings.resolved_staging_dir())
        ensure_path_owned(settings.resolved_vault_dir())
        settings.resolved_data_dir().mkdir(parents=True, exist_ok=True)

        store = Store(settings.db_path())
        store.init_schema()
        try:
            require_documents_for_known_pages(store)
        except LegacyDocumentsError as exc:
            console.print(f"[red]Cannot start sync: {exc}[/red]")
            return 2
        acquired, lock_msg = try_acquire_sync_lock(store, os.getpid())
        if not acquired:
            console.print(f"[red]Cannot start sync: {lock_msg}[/red]")
            return 2

        staging = settings.resolved_staging_dir()
        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir(parents=True)
        scope_json = sync_scope.to_json() if sync_scope else None
        if source_filter and not scope_json:
            scope_json = {"source_ids": source_filter}
        run_id = store.start_run(kind="sync", scope_json=scope_json)
        if job_id is not None:
            store.update_job(job_id, run_id=run_id)
        sf = load_sources(settings)

        stats = RunStats()
        own_client = fetch_client is None
        client = fetch_client or FetchClient(
            user_agent=settings.user_agent,
            max_concurrency=settings.max_concurrency,
            requests_per_second=settings.requests_per_second,
            max_retries=settings.max_retries,
            policy=FetchPolicy.from_settings(settings),
        )

        cancelled = False
        run_finished = False
        exit_code = 1
        lock_held = acquired

        try:
            enabled = enabled_sources(settings)
            if reporter:
                reporter.phase(
                    "discover",
                    index=0,
                    count=5,
                    label="Discovering sources",
                    total=max(1, len(enabled)),
                    unit="sources",
                )
            from apiripple.adapters.registry import default_adapter

            adapter = default_adapter()
            pages, discovery_failures = await adapter.discover(
                client, settings, source_filter=source_filter, sync_scope=sync_scope
            )
            stats.discovery_failures = discovery_failures
            stats.pages_discovered = len(pages)
            if reporter:
                reporter.advance(
                    max(0, len(enabled) - len(discovery_failures)),
                    message="Discovery complete",
                )
                reporter.phase(
                    "fetch",
                    index=1,
                    count=5,
                    label="Fetching pages",
                    total=max(1, len(pages)),
                    unit="pages",
                )
            console.print(f"Discovered {len(pages)} pages")
            page_id_by_cdn = assign_page_ids(pages)

            batch_size = settings.max_concurrency * 4
            done = 0
            with Progress() as progress:
                task = progress.add_task("Syncing pages", total=len(pages))
                for i in range(0, len(pages), batch_size):
                    if store.is_run_cancelled(run_id):
                        cancelled = True
                        break
                    chunk = pages[i : i + batch_size]
                    results = await asyncio.gather(
                        *[
                            _process_page(
                                client,
                                store,
                                settings,
                                p,
                                sf.page_base_url,
                                run_id,
                                stats,
                                staging,
                                page_id_by_cdn.get(p.cdn_source),
                            )
                            for p in chunk
                        ]
                    )
                    if not all(results):
                        cancelled = True
                        break
                    done += len(chunk)
                    if reporter:
                        reporter.advance(len(chunk), message=f"Synced {done}/{len(pages)}")
                    if progress_callback:
                        progress_callback(done, len(pages), f"Synced {done}/{len(pages)}")
                    store.update_run_progress(
                        run_id,
                        pages_done=done,
                        pages_total=len(pages),
                        message=f"Synced {done}/{len(pages)}",
                        cancelled=cancelled,
                    )
                    progress.advance(task, advance=len(chunk))

            from apiripple.render.slugs import moc_slug

            for api_title, links in stats.moc_links.items():
                slug = moc_slug(api_title)
                write_moc(staging, api_title, slug, render_moc_markdown(api_title, slug, links))

            if reporter:
                reporter.phase("sdk", index=2, count=5, label="SDK & OpenAPI digests", unit="step")
            sdk_summary: dict[str, Any] = {
                "releases": [],
                "package_versions": [],
                "openapi_changes": [],
            }
            try:
                tracker = SdkTracker(github_token=settings.github_token)
                sdk_summary["releases"] = tracker.fetch_recent_releases()
                sdk_summary["package_versions"] = tracker.fetch_package_versions()
                openapi_state_path = settings.resolved_data_dir() / "openapi_digests.json"
                prev_openapi = load_openapi_state(openapi_state_path)
                current_openapi = fetch_openapi_file_digests(tracker)
                sdk_summary["openapi_changes"] = tracker.summarize_openapi_changes(
                    prev_openapi, current_openapi
                )
                if current_openapi:
                    save_openapi_state(openapi_state_path, current_openapi)
            except Exception as exc:  # noqa: BLE001
                msg = str(exc)[:200]
                stats.errors.append(f"sdk_digest: {msg}")
                console.print(f"[yellow]SDK digest skipped: {msg}[/yellow]")
                if reporter:
                    reporter.log("warning", f"SDK digest skipped: {msg}")

            today = date.today()
            digest_md = render_digest_markdown(today, run_id, stats.page_changes, sdk_summary)
            changes_dir = staging / "_Changes"
            changes_dir.mkdir(parents=True, exist_ok=True)
            digest_name = f"{today.isoformat()} Run {run_id} Digest.md"
            (changes_dir / digest_name).write_text(digest_md, encoding="utf-8")
            write_digest_json(
                settings.resolved_data_dir() / "reports" / f"run-{run_id}.json",
                {
                    "run_id": run_id,
                    "date": today.isoformat(),
                    "stats": {
                        "pages_total": stats.pages_total,
                        "pages_ok": stats.pages_ok,
                        "pages_not_modified": stats.pages_not_modified,
                        "pages_failed": stats.pages_failed,
                    },
                    "changes": [
                        {
                            "page_key": c.page_key,
                            "display_name": c.display_name,
                            "portal_url": c.portal_url,
                            "is_new": c.is_new,
                            "items": [
                                {
                                    "category": i.category,
                                    "message": i.message,
                                    "severity": i.severity,
                                }
                                for i in c.items
                            ],
                        }
                        for c in stats.page_changes
                    ],
                    "sdk": sdk_summary,
                },
            )

            ensure_dashboard_templates(staging)
            _copy_dashboards(
                settings.repo_root / "vault-templates" / "_Dashboards",
                staging / "_Dashboards",
            )
            _copy_dashboards(settings.repo_root / "vault-templates" / "_Meta", staging / "_Meta")

            if reporter:
                reporter.advance(1, message="SDK digest complete")
                reporter.phase("swap", index=3, count=5, label="Vault swap", unit="step")

            if discovery_failures and stats.pages_discovered == 0:
                status = "failed"
            elif discovery_failures:
                status = "partial"
            elif cancelled:
                status = "cancelled"
            elif stats.pages_failed == 0:
                status = "success"
            else:
                status = "partial"

            may_swap = (
                not skip_vault_swap
                and not cancelled
                and stats.pages_discovered > 0
                and (stats.pages_ok + stats.pages_not_modified) > 0
            )
            if may_swap:
                aps_subdirs: set[str] | None = None
                if source_filter:
                    from_sync = {_sanitize_segment(t) for t in stats.moc_links}
                    aps_subdirs = from_sync or aps_folder_names_for_source_filter(
                        settings, source_filter
                    )
                scope_ids: set[str] | None = None
                if source_filter:
                    scope_ids = {s.id for s in enabled if s.id in source_filter}
                discovery_complete = _vault_archive_allowed(
                    discovery_failures=discovery_failures,
                    pages_failed=stats.pages_failed,
                    source_filter=source_filter,
                    sync_scope=sync_scope,
                )
                from apiripple.sinks.registry import default_sink

                sink = default_sink()
                sink.apply_staging(
                    staging,
                    settings.resolved_vault_dir(),
                    store,
                    success_ratio=stats.success_ratio,
                    threshold=settings.success_threshold,
                    aps_subdirs=aps_subdirs,
                    run_id=run_id,
                    seen_page_ids=set(stats.synced_page_ids),
                    discovery_complete=discovery_complete,
                    scope_source_ids=scope_ids,
                )
                if reporter:
                    reporter.advance(1, message="Vault updated")
            elif not skip_vault_swap and staging.exists() and cancelled:
                shutil.rmtree(staging, ignore_errors=True)
            elif reporter and not may_swap:
                reporter.log("info", "Vault swap skipped")

            store.finish_run(
                run_id,
                status=status,
                pages_total=stats.pages_discovered,
                pages_ok=stats.pages_ok,
                pages_not_modified=stats.pages_not_modified,
                pages_failed=stats.pages_failed,
                summary={
                    "errors": stats.errors[:50],
                    "change_count": len(stats.page_changes),
                    "discovery_failures": discovery_failures,
                    "cancelled": cancelled,
                },
            )
            run_finished = True
            console.print(
                f"Done run #{run_id}: ok={stats.pages_ok} 304={stats.pages_not_modified} "
                f"failed={stats.pages_failed} ratio={stats.success_ratio:.1%}"
            )
            if settings.graph_rebuild_after_run and not cancelled and not discovery_failures:
                from apiripple.ontology.project import rebuild_graph

                if reporter:
                    reporter.phase("graph", index=4, count=5, label="Graph rebuild", unit="step")
                rebuild_graph(settings, reporter=reporter, push_neo4j=False)
                if reporter:
                    reporter.advance(1, message="Graph rebuilt")
            exit_code = (
                0
                if not discovery_failures and stats.success_ratio >= settings.success_threshold
                else 1
            )
            return exit_code
        except Exception as exc:
            if not run_finished:
                store.finish_run(
                    run_id,
                    status="failed",
                    pages_total=stats.pages_discovered,
                    pages_ok=stats.pages_ok,
                    pages_not_modified=stats.pages_not_modified,
                    pages_failed=stats.pages_failed,
                    summary={
                        "errors": stats.errors[:50] + [str(exc)[:200]],
                        "change_count": len(stats.page_changes),
                        "discovery_failures": stats.discovery_failures,
                        "cancelled": cancelled,
                    },
                )
                run_finished = True
            raise
        finally:
            if not run_finished:
                store.finish_run(
                    run_id,
                    status="interrupted",
                    pages_total=stats.pages_discovered,
                    pages_ok=stats.pages_ok,
                    pages_not_modified=stats.pages_not_modified,
                    pages_failed=stats.pages_failed,
                    summary={
                        "errors": stats.errors[:50],
                        "change_count": len(stats.page_changes),
                        "discovery_failures": stats.discovery_failures,
                        "cancelled": cancelled,
                    },
                )
            if own_client:
                await client.aclose()
            if lock_held:
                release_sync_lock(store, os.getpid())
