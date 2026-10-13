from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.progress import Progress

from tas_sync.config import Settings, get_settings
from tas_sync.diff.engine import diff_documents
from tas_sync.discovery.toc import DiscoveredPage
from tas_sync.parse.html_parser import parse_html_page
from tas_sync.parse.models import PageDocument
from tas_sync.store.db import Store, content_hash_bytes, page_key, write_raw_snapshot

console = Console()


def _discovered_from_row(row) -> DiscoveredPage:
    snap = json.loads(row["model_json"]) if row["model_json"] else {}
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
        is_changelog=snap.get("kind") == "changelog"
        or "change_history" in row["cdn_source"]
        or "changelog" in row["cdn_source"].lower(),
    )


def _raw_path(settings: Settings, content_hash: str) -> Path | None:
    digest = content_hash.removeprefix("sha256:")
    path = settings.raw_html_dir() / digest[:2] / f"{digest}.html"
    return path if path.exists() else None


def reparse_all(
    settings: Settings | None = None,
    *,
    limit: int | None = None,
    reporter: Any | None = None,
) -> int:
    settings = settings or get_settings()
    store = Store(settings.db_path())
    store.init_schema()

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

    total = len(page_rows)
    if reporter:
        reporter.phase("reparse", index=0, count=1, label="Reparsing pages", total=total, unit="pages")

    updated = 0
    failed = 0

    def _one_row(row) -> None:
        nonlocal updated, failed
        if reporter:
            reporter.check_cancel()
        raw = _raw_path(settings, row["content_hash"])
        if raw is None:
            failed += 1
            if reporter:
                reporter.advance(1)
            return
        html = raw.read_bytes()
        page = _discovered_from_row(row)
        doc = parse_html_page(page, html)
        key = page_key(page.source_id, page.cdn_source)
        digest = content_hash_bytes(html)
        previous = store.latest_snapshot(key)
        diff_documents(page_key=key, previous=previous, current=doc)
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
