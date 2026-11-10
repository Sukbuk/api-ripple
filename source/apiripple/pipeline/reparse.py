from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

from rich.console import Console
from rich.progress import Progress

from apiripple.config import Settings, get_settings
from apiripple.diff.engine import diff_documents
from apiripple.discovery.toc import DiscoveredPage
from apiripple.identity.page_id import compute_page_id
from apiripple.parse.html_parser import parse_html_page
from apiripple.pipeline.document_base import previous_document_snapshot
from apiripple.pipeline.page import render_page_markdown_for_store
from apiripple.pipeline.preflight import LegacyDocumentsError, require_documents_for_known_pages
from apiripple.pipeline.version import persist_page_version
from apiripple.store.db import Store, content_hash_bytes, page_key
from apiripple.sync_lock import (
    active_source_locks,
    refresh_sync_lock_heartbeat,
    release_sync_lock,
    try_acquire_sync_lock,
)

console = Console()


def discovered_from_row(row) -> DiscoveredPage:
    snap = json.loads(row["model_json"]) if row["model_json"] else {}
    chain = snap.get("url_path_chain") or ([snap.get("url_path")] if snap.get("url_path") else [])
    return DiscoveredPage(
        source_id=row["source_id"],
        api_name=snap.get("api_name") or row["source_id"].split("_")[0],
        api_title=snap.get("api_title") or row["source_id"],
        doc_version=snap.get("doc_version") or "v1",
        display_name=row["display_name"] or snap.get("display_name") or "",
        url_path=snap.get("url_path") or "",
        cdn_source=row["cdn_source"],
        portal_url=row["portal_url"] or snap.get("portal_url") or "",
        breadcrumb=snap.get("breadcrumb") or [],
        url_path_chain=chain,
        is_changelog=snap.get("kind") == "changelog"
        or "change_history" in row["cdn_source"]
        or "changelog" in row["cdn_source"].lower(),
    )


def raw_path(settings: Settings, content_hash: str) -> Path | None:
    digest = content_hash.removeprefix("sha256:")
    path = settings.raw_html_dir() / digest[:2] / f"{digest}.html"
    return path if path.exists() else None


def reparse_all(
    settings: Settings | None = None,
    *,
    limit: int | None = None,
    reporter: Any | None = None,
    run_id: int | None = None,
    dry_run: bool = False,
) -> int:
    """
    Re-parse raw HTML for **current** ``pages`` rows only (PIPE-1 fix).
    Preserves ``page_id`` from the DB; diffs against ``page_versions`` / documents when present.
    """
    settings = settings or get_settings()
    store = Store(settings.db_path())
    store.init_schema()

    try:
        require_documents_for_known_pages(store)
    except LegacyDocumentsError as exc:
        console.print(f"[red]Cannot reparse: {exc}[/red]")
        return 2

    acquired, lock_msg = try_acquire_sync_lock(store, os.getpid())
    if not acquired:
        console.print(f"[red]Cannot reparse: {lock_msg}[/red]")
        return 2
    running = active_source_locks(store)
    if running:
        release_sync_lock(store, os.getpid())
        console.print(f"[red]Cannot reparse: sources running: {', '.join(sorted(running))}[/red]")
        return 2

    own_run = run_id is None
    if own_run:
        run_id = store.start_run(kind="reparse")

    with store.connect() as conn:
        page_rows = conn.execute(
            """
            SELECT p.*, d.model_json
            FROM pages p
            LEFT JOIN page_registry r ON r.page_key = p.page_key
            LEFT JOIN page_versions v ON v.id = r.current_version_id
            LEFT JOIN documents d ON d.content_hash = v.content_hash
            -- Only APS pages are stored as HTML that this parser can read again.
            WHERE NOT EXISTS (
                SELECT 1 FROM sources s WHERE s.id = p.source_id AND s.adapter != 'aps_toc'
            )
            ORDER BY p.page_key
            """
        ).fetchall()

    if limit is not None:
        page_rows = page_rows[:limit]

    total = len(page_rows)
    if reporter:
        reporter.phase(
            "reparse", index=0, count=1, label="Reparsing pages", total=total, unit="pages"
        )

    updated = 0
    skipped = 0
    failed = 0
    status = "success"

    try:

        def _one_row(row) -> None:
            nonlocal updated, skipped, failed
            if reporter:
                reporter.check_cancel()
            refresh_sync_lock_heartbeat(store, os.getpid())

            raw = raw_path(settings, row["content_hash"])
            if raw is None:
                skipped += 1
                if reporter:
                    reporter.advance(1)
                return

            page = discovered_from_row(row)
            key = page_key(page.source_id, page.cdn_source)
            pid = (row["page_id"] or "").strip() or compute_page_id(page)

            if dry_run:
                updated += 1
                if reporter:
                    reporter.advance(1)
                return

            html = raw.read_bytes()
            doc = parse_html_page(page, html)
            doc.page_id = pid
            digest = content_hash_bytes(html)

            previous = previous_document_snapshot(store, page_id=pid, page_key=key)
            change_set = diff_documents(page_key=key, previous=previous, current=doc, origin="tool")
            if change_set.items:
                for seq, item in enumerate(change_set.items):
                    detail = item.as_detail()
                    detail["origin"] = "tool"
                    store.record_change(
                        run_id, key, item.category, detail, source_id=page.source_id, seq=seq
                    )

            store.upsert_page(
                key,
                source_id=page.source_id,
                cdn_source=page.cdn_source,
                portal_url=page.portal_url,
                display_name=page.display_name,
                etag=row["etag"],
                last_modified=row["last_modified"],
                content_hash=digest,
                content_changed=row["content_hash"] != digest,
                page_id=pid,
            )
            md = render_page_markdown_for_store(store, key, doc)
            version_id = persist_page_version(
                store,
                page_id=pid,
                page_key=key,
                source_id=page.source_id,
                doc=doc,
                run_id=run_id,
                markdown=md,
                note_path=None,
            )
            if version_id is not None:
                updated += 1
            else:
                skipped += 1
            if reporter:
                reporter.advance(1)

        if reporter is None:
            with Progress() as progress:
                task = progress.add_task("Reparsing", total=total)
                for row in page_rows:
                    try:
                        _one_row(row)
                    except Exception:
                        logger.exception("Reparse failed for page_key=%s", row.get("page_key"))
                        failed += 1
                    progress.advance(task)
        else:
            for row in page_rows:
                try:
                    _one_row(row)
                except Exception:
                    logger.exception("Reparse failed for page_key=%s", row.get("page_key"))
                    failed += 1

        if failed and updated:
            status = "partial"
        elif failed:
            status = "failed"
        elif skipped and not updated:
            status = "partial"
    finally:
        release_sync_lock(store, os.getpid())
        if own_run and run_id is not None:
            store.finish_run(
                run_id,
                status=status if not dry_run else "success",
                pages_total=total,
                pages_ok=updated,
                pages_not_modified=skipped,
                pages_failed=failed,
                summary={
                    "dry_run": dry_run,
                    "updated": updated,
                    "skipped": skipped,
                    "failed": failed,
                },
            )

    console.print(
        f"Reparse done: updated={updated} skipped={skipped} failed={failed} dry_run={dry_run}"
    )
    return 1 if failed else 0
