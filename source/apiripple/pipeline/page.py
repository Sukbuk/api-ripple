from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from apiripple.config import Settings, get_settings, load_sources
from apiripple.diff.engine import diff_documents
from apiripple.discovery.toc import DiscoveredPage
from apiripple.fetch.client import FetchClient
from apiripple.identity.page_id import compute_page_id
from apiripple.parse.models import PageDocument
from apiripple.pipeline.document_base import current_document_model, previous_document_snapshot
from apiripple.pipeline.notes import NoteBatch
from apiripple.pipeline.stats import RunStats
from apiripple.pipeline.version import persist_page_version
from apiripple.render.markdown import render_page_markdown
from apiripple.render.obsidian import prepare_doc_for_obsidian
from apiripple.store.db import Store, content_hash_bytes, page_key, write_raw_snapshot
from apiripple.vault.emit import NoteFolder, vault_relative_path


@dataclass
class PageContext:
    """Per-source inputs for ``process_page``; the registry supplies them, not the YAML."""

    page_base_url: str
    portal_base_url: str
    parse: Callable[[DiscoveredPage, bytes], list[PageDocument]]
    folder: NoteFolder | None = None
    # Re-resolves a page whose CDN path 404s, through the same policy-bound client.
    refresh: Callable[[DiscoveredPage], Awaitable[DiscoveredPage | None]] | None = None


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


def _render(store: Store, key: str, doc: PageDocument, ctx: PageContext) -> str:
    return render_page_markdown_for_store(
        store,
        key,
        doc,
        portal_base_url=ctx.portal_base_url,
        page_base_url=ctx.page_base_url,
    )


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
    url = f"{ctx.page_base_url}/{page.cdn_source}"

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
        snap = current_document_model(store, page_id=pid, page_key=key)
        if snap:
            doc = PageDocument.model_validate(snap)
            doc.page_id = pid
            md = _render(store, key, doc, ctx)
            rel = batch.put(vault_relative_path(doc, ctx.folder).as_posix(), md)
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
            stats.synced_page_ids.add(pid)
        return True

    if result.error or result.status_code != 200:
        if result.status_code == 404:
            refreshed = await ctx.refresh(page) if ctx.refresh else None
            if refreshed and refreshed.cdn_source != page.cdn_source:
                page = refreshed
                url = f"{ctx.page_base_url}/{page.cdn_source}"
                result = await client.get(url)
        if result.error or result.status_code != 200:
            stats.pages_failed += 1
            stats.errors.append(f"{page.cdn_source}: {result.error or result.status_code}")
            snap = current_document_model(store, page_id=pid, page_key=key)
            if snap:
                doc = PageDocument.model_validate(snap)
                doc.page_id = pid
                md = _render(store, key, doc, ctx)
                rel = batch.put(vault_relative_path(doc, ctx.folder).as_posix(), md)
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
                stats.synced_page_ids.add(pid)
            return True

    digest = content_hash_bytes(result.body)
    write_raw_snapshot(settings.raw_html_dir(), digest, result.body)
    doc = ctx.parse(page, result.body)[0]
    doc.page_id = pid
    previous = previous_document_snapshot(store, page_id=pid, page_key=key)
    change_set = diff_documents(page_key=key, previous=previous, current=doc)
    if change_set.items:
        stats.page_changes.append(change_set)
        for item in change_set.items:
            detail = item.as_detail()
            store.record_change(run_id, key, item.category, detail)
            from apiripple.notify.hub import maybe_notify_breaking_change

            maybe_notify_breaking_change(
                store,
                page_key=key,
                run_id=run_id,
                detail=detail,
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

    md = _render(store, key, doc, ctx)
    rel = batch.put(vault_relative_path(doc, ctx.folder).as_posix(), md)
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
    from apiripple.relations.extract import extract_relations

    store.replace_doc_relations(pid, extract_relations(doc))
    api_title = doc.api_title or doc.api_name
    stats.moc_links.setdefault(api_title, []).append(rel)
    stats.pages_ok += 1
    stats.synced_page_ids.add(pid)
    return True
