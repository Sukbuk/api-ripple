from __future__ import annotations

import asyncio
import json
import os
import shutil
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Callable

from rich.console import Console
from rich.progress import Progress

from tas_sync.config import Settings, enabled_sources, get_settings, load_sources
from tas_sync.diff.engine import PageChangeSet, diff_documents
from tas_sync.discovery.toc import DiscoveredPage, discover_from_toc_json
from tas_sync.identity.page_id import compute_page_id
from tas_sync.pipeline.version import persist_page_version
from tas_sync.fetch.client import FetchClient, fetch_json
from tas_sync.parse.html_parser import parse_html_page
from tas_sync.parse.models import PageDocument
from tas_sync.render.markdown import render_digest_markdown, render_moc_markdown, render_page_markdown, write_digest_json
from tas_sync.sdk.tracker import (
    SdkTracker,
    fetch_openapi_file_digests,
    load_openapi_state,
    save_openapi_state,
)
from tas_sync.sync_lock import release_sync_lock, try_acquire_sync_lock
from tas_sync.store.db import Store, content_hash_bytes, page_key, write_raw_snapshot
from tas_sync.vault.emit import (
    _sanitize_segment,
    atomic_swap_staging,
    ensure_dashboard_templates,
    note_path,
    vault_relative_path,
    write_moc,
    write_note,
)

console = Console()


@dataclass
class RunStats:
    pages_discovered: int = 0
    pages_total: int = 0
    pages_ok: int = 0
    pages_not_modified: int = 0
    pages_failed: int = 0
    discovery_failures: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    page_changes: list[PageChangeSet] = field(default_factory=list)
    moc_links: dict[str, list[str]] = field(default_factory=dict)

    @property
    def success_ratio(self) -> float:
        if self.pages_discovered == 0:
            return 0.0
        return (self.pages_ok + self.pages_not_modified) / self.pages_discovered


async def _refresh_toc_page(page: DiscoveredPage, settings: Settings) -> DiscoveredPage | None:
    sf = load_sources(settings)
    src_cfg = next((s for s in enabled_sources(settings) if s.id == page.source_id), None)
    if not src_cfg:
        return None
    client = FetchClient(
        user_agent=settings.user_agent,
        max_concurrency=2,
        requests_per_second=2.0,
        max_retries=2,
    )
    try:
        url = f"{sf.toc_base_url}/{page.source_id}.json"
        status, toc, err = await fetch_json(client, url)
        if err or not toc:
            return None
        pages = discover_from_toc_json(page.source_id, src_cfg.title, sf.portal_base_url, toc)
        for p in pages:
            if p.url_path == page.url_path:
                return p
    finally:
        await client.aclose()
    return None


def _render_md(store: Store, key: str, doc: PageDocument) -> str:
    row = store.get_page(key)
    first_seen = row["first_seen"] if row else None
    last_changed = row["last_changed"] if row else None
    return render_page_markdown(doc, first_seen=first_seen, last_changed=last_changed)


async def discover_sources(
    client: FetchClient,
    settings: Settings,
    source_filter: list[str] | None = None,
) -> tuple[list[DiscoveredPage], list[str]]:
    sf = load_sources(settings)
    pages: list[DiscoveredPage] = []
    failures: list[str] = []
    for src in enabled_sources(settings):
        if source_filter and src.id not in source_filter:
            continue
        url = f"{sf.toc_base_url}/{src.id}.json"
        status, toc, err = await fetch_json(client, url)
        if err or not toc:
            console.print(f"[red]TOC failed[/red] {src.id}: {err or status}")
            failures.append(src.id)
            continue
        pages.extend(
            discover_from_toc_json(src.id, src.title, sf.portal_base_url, toc)
        )
    return pages, failures


async def _process_page(
    client: FetchClient,
    store: Store,
    settings: Settings,
    page: DiscoveredPage,
    sf_page_base: str,
    run_id: int,
    stats: RunStats,
    staging_root: Path,
) -> bool:
    if store.is_run_cancelled(run_id):
        return False
    stats.pages_total += 1
    key = page_key(page.source_id, page.cdn_source)
    pid = compute_page_id(page)
    existing = store.get_page(key)
    url = f"{sf_page_base}/{page.cdn_source}"

    result = await client.get(
        url,
        etag=existing["etag"] if existing else None,
        last_modified=existing["last_modified"] if existing else None,
    )

    if result.not_modified:
        stats.pages_not_modified += 1
        store.touch_not_modified(
            key,
            etag=result.etag or (existing["etag"] if existing else None),
            last_modified=result.last_modified or (existing["last_modified"] if existing else None),
        )
        snap = store.latest_snapshot(key)
        if snap:
            doc = PageDocument.model_validate(snap)
            doc.page_id = pid
            md = _render_md(store, key, doc)
            rel = vault_relative_path(doc).as_posix()
            write_note(staging_root, doc, md)
            persist_page_version(
                store,
                page_id=pid,
                page_key=key,
                source_id=page.source_id,
                doc=doc,
                run_id=run_id,
                markdown=md,
                note_path=rel,
            )
            api_title = doc.api_title or doc.api_name
            stats.moc_links.setdefault(api_title, []).append(rel)
        return True

    if result.error or result.status_code != 200:
        if result.status_code == 404:
            refreshed = await _refresh_toc_page(page, settings)
            if refreshed and refreshed.cdn_source != page.cdn_source:
                page = refreshed
                url = f"{sf_page_base}/{page.cdn_source}"
                result = await client.get(url)
        if result.error or result.status_code != 200:
            stats.pages_failed += 1
            stats.errors.append(f"{page.cdn_source}: {result.error or result.status_code}")
            snap = store.latest_snapshot(key)
            if snap:
                doc = PageDocument.model_validate(snap)
                doc.page_id = pid
                md = _render_md(store, key, doc)
                rel = vault_relative_path(doc).as_posix()
                write_note(staging_root, doc, md)
                persist_page_version(
                    store,
                    page_id=pid,
                    page_key=key,
                    source_id=page.source_id,
                    doc=doc,
                    run_id=run_id,
                    markdown=md,
                    note_path=rel,
                )
                api_title = doc.api_title or doc.api_name
                stats.moc_links.setdefault(api_title, []).append(rel)
            return True

    digest = content_hash_bytes(result.body)
    write_raw_snapshot(settings.raw_html_dir(), digest, result.body)
    doc = parse_html_page(page, result.body)
    doc.page_id = pid
    previous = store.latest_snapshot(key)
    change_set = diff_documents(page_key=key, previous=previous, current=doc)
    if change_set.items:
        stats.page_changes.append(change_set)
        for item in change_set.items:
            store.record_change(
                run_id,
                key,
                item.category,
                {"message": item.message, "severity": item.severity},
            )

    store.upsert_page(
        key,
        source_id=page.source_id,
        cdn_source=page.cdn_source,
        portal_url=page.portal_url,
        display_name=page.display_name,
        etag=result.etag,
        last_modified=result.last_modified,
        content_hash=digest,
        content_changed=not existing or existing["content_hash"] != digest,
        page_id=pid,
    )
    store.save_snapshot(key, digest, doc.model_snapshot())

    md = _render_md(store, key, doc)
    rel = vault_relative_path(doc).as_posix()
    write_note(staging_root, doc, md)
    persist_page_version(
        store,
        page_id=pid,
        page_key=key,
        source_id=page.source_id,
        doc=doc,
        run_id=run_id,
        markdown=md,
        note_path=rel,
    )
    api_title = doc.api_title or doc.api_name
    stats.moc_links.setdefault(api_title, []).append(rel)
    stats.pages_ok += 1
    return True


async def run_sync(
    *,
    settings: Settings | None = None,
    source_filter: list[str] | None = None,
    skip_vault_swap: bool = False,
    progress_callback: Callable[[int, int, str], None] | None = None,
    job_id: int | None = None,
    reporter: Any | None = None,
) -> int:
    settings = settings or get_settings()
    from tas_sync.path_safety import ensure_path_owned

    ensure_path_owned(settings.resolved_data_dir())
    ensure_path_owned(settings.resolved_staging_dir())
    ensure_path_owned(settings.resolved_vault_dir())
    settings.resolved_data_dir().mkdir(parents=True, exist_ok=True)

    store = Store(settings.db_path())
    store.init_schema()
    acquired, lock_msg = try_acquire_sync_lock(store, os.getpid())
    if not acquired:
        console.print(f"[red]Cannot start sync: {lock_msg}[/red]")
        return 2

    staging = settings.resolved_staging_dir()
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    run_id = store.start_run()
    if job_id is not None:
        store.update_job(job_id, run_id=run_id)
    sf = load_sources(settings)

    stats = RunStats()
    client = FetchClient(
        user_agent=settings.user_agent,
        max_concurrency=settings.max_concurrency,
        requests_per_second=settings.requests_per_second,
        max_retries=settings.max_retries,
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
        pages, discovery_failures = await discover_sources(client, settings, source_filter)
        stats.discovery_failures = discovery_failures
        stats.pages_discovered = len(pages)
        if reporter:
            reporter.advance(max(0, len(enabled) - len(discovery_failures)), message="Discovery complete")
            reporter.phase(
                "fetch",
                index=1,
                count=5,
                label="Fetching pages",
                total=max(1, len(pages)),
                unit="pages",
            )
        console.print(f"Discovered {len(pages)} pages")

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

        for api_title, links in stats.moc_links.items():
            parts = api_title.split() if api_title else []
            slug = parts[0].lower() if parts else "api"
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
            save_openapi_state(openapi_state_path, current_openapi)
        except Exception as exc:  # noqa: BLE001 — SDK digest must not fail the sync run
            msg = str(exc)[:200]
            stats.errors.append(f"sdk_digest: {msg}")
            console.print(f"[yellow]SDK digest skipped: {msg}[/yellow]")
            if reporter:
                reporter.log("warning", f"SDK digest skipped: {msg}")

        today = date.today()
        digest_md = render_digest_markdown(today, run_id, stats.page_changes, sdk_summary)
        changes_dir = staging / "_Changes"
        changes_dir.mkdir(parents=True, exist_ok=True)
        digest_name = f"{today.isoformat()} Weekly Digest.md"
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
        _copy_dashboards(settings.repo_root / "vault-templates" / "_Dashboards", staging / "_Dashboards")
        _copy_dashboards(settings.repo_root / "vault-templates" / "_Meta", staging / "_Meta")

        if reporter:
            reporter.advance(1, message="SDK digest complete")
            reporter.phase("swap", index=3, count=5, label="Vault swap", unit="step")

        if discovery_failures:
            status = "failed"
        elif cancelled:
            status = "cancelled"
        elif stats.pages_failed == 0:
            status = "success"
        else:
            status = "partial"

        may_swap = (
            not skip_vault_swap
            and not cancelled
            and not discovery_failures
            and stats.pages_discovered > 0
        )
        if may_swap:
            aps_subdirs: set[str] | None = None
            if source_filter:
                enabled_by_id = {s.id: s for s in enabled_sources(settings)}
                aps_subdirs = {
                    _sanitize_segment(enabled_by_id[sid].title)
                    for sid in source_filter
                    if sid in enabled_by_id
                }
            atomic_swap_staging(
                staging,
                settings.resolved_vault_dir(),
                success_ratio=stats.success_ratio,
                threshold=settings.success_threshold,
                aps_subdirs=aps_subdirs,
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
            from tas_sync.ontology.project import rebuild_graph

            if reporter:
                reporter.phase("graph", index=4, count=5, label="Graph rebuild", unit="step")
            rebuild_graph(settings, reporter=reporter, push_neo4j=False)
            if reporter:
                reporter.advance(1, message="Graph rebuilt")
        exit_code = 0 if not discovery_failures and stats.success_ratio >= settings.success_threshold else 1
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
        await client.aclose()
        if lock_held:
            release_sync_lock(store, os.getpid())


def _copy_dashboards(src: Path, dest: Path) -> None:
    if not src.exists():
        return
    dest.mkdir(parents=True, exist_ok=True)
    for item in src.glob("*.md"):
        shutil.copy2(item, dest / item.name)


async def doctor(settings: Settings | None = None) -> int:
    settings = settings or get_settings()
    sf = load_sources(settings)
    client = FetchClient(
        user_agent=settings.user_agent,
        max_concurrency=4,
        requests_per_second=2.0,
        max_retries=2,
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
