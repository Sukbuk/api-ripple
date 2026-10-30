from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from apiripple.config import Settings, get_settings, load_sources
from apiripple.discovery.toc import DiscoveredPage
from apiripple.fetch.client import FetchClient
from apiripple.identity.page_id import compute_page_id
from apiripple.parse.models import PageDocument
from apiripple.pipeline.ingest import DiffFn, ingest_document, reuse_stored_document
from apiripple.pipeline.notes import NoteBatch
from apiripple.pipeline.stats import RunStats
from apiripple.render.markdown import render_page_markdown
from apiripple.render.obsidian import prepare_doc_for_obsidian
from apiripple.store.db import Store, content_hash_bytes, page_key, write_raw_snapshot
from apiripple.vault.emit import NoteFolder


@dataclass
class PageContext:
    """Per-source inputs for ``process_page``; the registry supplies them, not the YAML."""

    page_base_url: str
    portal_base_url: str
    parse: Callable[[DiscoveredPage, bytes], list[PageDocument]]
    folder: NoteFolder | None = None
    # Re-resolves a page whose CDN path 404s, through the same policy-bound client.
    refresh: Callable[[DiscoveredPage], Awaitable[DiscoveredPage | None]] | None = None
    # The adapter's own comparison of a new document with the stored one.
    diff: DiffFn | None = None
    # Where to fetch an artifact from. The default is APS: ``<page_base_url>/<cdn_source>``.
    url_for: Callable[[DiscoveredPage], str] | None = None


def render_page_markdown_for_store(
    store: Store,
    key: str,
    doc: PageDocument,
    settings: Settings | None = None,
    *,
    portal_base_url: str | None = None,
    page_base_url: str | None = None,
) -> str:
    if portal_base_url is None or page_base_url is None:
        sf = load_sources(settings or get_settings())
        portal_base_url = portal_base_url or sf.portal_base_url
        page_base_url = page_base_url or sf.page_base_url
    doc = prepare_doc_for_obsidian(
        doc,
        portal_base_url=portal_base_url,
        page_base_url=page_base_url,
    )
    row = store.get_page(key)
    first_seen = row["first_seen"] if row else None
    last_changed = row["last_changed"] if row else None
    return render_page_markdown(doc, first_seen=first_seen, last_changed=last_changed)


async def process_page(
    client: FetchClient,
    store: Store,
    settings: Settings,
    page: DiscoveredPage,
    ctx: PageContext,
    run_id: int,
    stats: RunStats,
    batch: NoteBatch,
    resolved_page_id: str | None = None,
) -> bool:
    if store.is_run_cancelled(run_id):
        return False
    stats.pages_total += 1
    key = page_key(page.source_id, page.cdn_source)
    pid = resolved_page_id or compute_page_id(page)
    existing = store.get_page(key)

    def url_of(p: DiscoveredPage) -> str:
        return ctx.url_for(p) if ctx.url_for else f"{ctx.page_base_url}/{p.cdn_source}"

    result = await client.get(
        url_of(page),
        etag=existing["etag"] if existing else None,
        last_modified=existing["last_modified"] if existing else None,
    )

    def reuse() -> None:
        reuse_stored_document(
            store, page=page, pid=pid, key=key, ctx=ctx, run_id=run_id, stats=stats, batch=batch
        )

    if result.not_modified:
        stats.pages_not_modified += 1
        store.touch_not_modified(
            key,
            etag=result.etag or (existing["etag"] if existing else None),
            last_modified=result.last_modified or (existing["last_modified"] if existing else None),
        )
        reuse()
        return True

    if result.error or result.status_code != 200:
        if result.status_code == 404:
            refreshed = await ctx.refresh(page) if ctx.refresh else None
            if refreshed and refreshed.cdn_source != page.cdn_source:
                page = refreshed  # the page keeps its identity (``key``); only its address moved
                result = await client.get(url_of(page))
        if result.error or result.status_code != 200:
            stats.pages_failed += 1
            stats.errors.append(f"{page.cdn_source}: {result.error or result.status_code}")
            reuse()
            return True

    digest = content_hash_bytes(result.body)
    write_raw_snapshot(settings.raw_html_dir(), digest, result.body)
    doc = ctx.parse(page, result.body)[0]
    ingest_document(
        store,
        page=page,
        doc=doc,
        pid=pid,
        ctx=ctx,
        run_id=run_id,
        stats=stats,
        batch=batch,
        key=key,
        etag=result.etag,
        last_modified=result.last_modified,
        content_hash=digest,
    )
    return True
