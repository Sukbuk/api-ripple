from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.progress import Progress

from tas_sync.config import Settings, get_settings
from tas_sync.diff.engine import diff_documents
from tas_sync.discovery.toc import DiscoveredPage
from tas_sync.identity.page_id import assign_page_ids, compute_page_id
from tas_sync.parse.html_parser import parse_html_page
from tas_sync.pipeline.page import render_page_markdown_for_store
from tas_sync.pipeline.version import persist_page_version
from tas_sync.store.db import Store, content_hash_bytes, page_key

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
) -> int:
    settings = settings or get_settings()
    store = Store(settings.db_path())
    store.init_schema()
    if run_id is None:
        run_id = store.start_run(kind="reparse")

    with store.connect() as conn:
        page_rows = conn.execute(
            """
            SELECT p.*, s.model_json
            FROM pages p
            LEFT JOIN snapshots s ON s.page_key = p.page_key
            AND s.id = (SELECT MAX(id) FROM snapshots WHERE page_key = p.page_key)
            ORDER BY p.page_key
            """
        ).fetchall()

    if limit is not None:
        page_rows = page_rows[:limit]

    discovered = [discovered_from_row(row) for row in page_rows]
    page_id_by_cdn = assign_page_ids(discovered)

    total = len(page_rows)
    if reporter:
        reporter.phase("reparse", index=0, count=1, label="Reparsing pages", total=total, unit="pages")

    updated = 0
    failed = 0

    def _one_row(row) -> None:
        nonlocal updated, failed
        if reporter:
            reporter.check_cancel()
        raw = raw_path(settings, row["content_hash"])
        if raw is None:
            failed += 1
            if reporter:
                reporter.advance(1)
            return
        html = raw.read_bytes()
        page = discovered_from_row(row)
        doc = parse_html_page(page, html)
        pid = page_id_by_cdn.get(page.cdn_source) or compute_page_id(page)
        doc.page_id = pid
        key = page_key(page.source_id, page.cdn_source)
        digest = content_hash_bytes(html)
        previous = store.latest_snapshot(key)
        change_set = diff_documents(page_key=key, previous=previous, current=doc)
        if change_set.items:
            for item in change_set.items:
                detail = item.as_detail()
                detail["origin"] = "tool"
                store.record_change(run_id, key, item.category, detail)
        store.save_snapshot(key, digest, doc.model_snapshot())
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
        persist_page_version(
            store,
            page_id=pid,
            page_key=key,
            source_id=page.source_id,
            doc=doc,
            run_id=run_id,
            markdown=md,
            note_path=None,
        )
        updated += 1
        if reporter:
            reporter.advance(1)

    if reporter is None:
        with Progress() as progress:
            task = progress.add_task("Reparsing", total=total)
            for row in page_rows:
                _one_row(row)
                progress.advance(task)
    else:
        for row in page_rows:
            _one_row(row)

    console.print(f"Reparse done: updated={updated} failed={failed}")
    return 1 if failed else 0
