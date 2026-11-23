"""Turn one parsed document into a stored version, a note and change records.

Shared by every adapter: ``process_page`` calls it after fetching and parsing one HTML page;
``ingest_bundle`` calls it for each document read out of one file (an OpenAPI spec, a feed).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from apiripple.diff.engine import ChangeItem, PageChangeSet, diff_documents
from apiripple.discovery.toc import DiscoveredPage
from apiripple.parse.models import PageDocument
from apiripple.pipeline.constants import PARSER_VERSION
from apiripple.pipeline.document_base import (
    current_document_model,
    previous_document_snapshot,
    stored_parser_version,
)
from apiripple.pipeline.notes import NoteBatch
from apiripple.pipeline.stats import RunStats
from apiripple.pipeline.version import persist_page_version
from apiripple.render.markdown import render_page_markdown
from apiripple.render.obsidian import prepare_doc_for_obsidian
from apiripple.store.db import Store, page_key
from apiripple.vault.emit import vault_relative_path

if TYPE_CHECKING:
    from apiripple.pipeline.page import PageContext

DiffFn = Callable[[str, dict[str, Any] | None, PageDocument], PageChangeSet]


def default_diff(key: str, previous: dict[str, Any] | None, current: PageDocument) -> PageChangeSet:
    return diff_documents(page_key=key, previous=previous, current=current)


def render_note(
    store: Store, key: str, doc: PageDocument, *, portal_base_url: str, page_base_url: str
) -> str:
    prepared = prepare_doc_for_obsidian(
        doc, portal_base_url=portal_base_url, page_base_url=page_base_url
    )
    row = store.get_page(key)
    return render_page_markdown(
        prepared,
        first_seen=row["first_seen"] if row else None,
        last_changed=row["last_changed"] if row else None,
    )


def record_changes(
    store: Store,
    stats: RunStats,
    run_id: int,
    key: str,
    change_set: PageChangeSet,
    source_id: str | None = None,
) -> None:
    if not change_set.items:
        return
    stats.page_changes.append(change_set)
    from apiripple.notify.hub import maybe_notify_breaking_change

    for seq, item in enumerate(change_set.items):
        detail = item.as_detail()
        stored = store.record_change(
            run_id, key, item.category, detail, source_id=source_id, seq=seq
        )
        if stored is not None:
            from apiripple.intel.risk import classify

            cls = classify(item.category, detail)
            maybe_notify_breaking_change(
                store,
                page_key=key,
                run_id=run_id,
                detail=detail,
                change_id=stored,
                technical_risk=cls.technical_risk,
                risk_basis=cls.risk_basis,
                evidence_url=change_set.portal_url or None,
            )


def emit_note(
    store: Store,
    *,
    page: DiscoveredPage,
    doc: PageDocument,
    pid: str,
    key: str,
    ctx: PageContext,
    run_id: int,
    batch: NoteBatch,
    stats: RunStats,
) -> str:
    md = render_note(
        store,
        key,
        doc,
        portal_base_url=ctx.portal_base_url,
        page_base_url=ctx.page_base_url,
    )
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
    return rel


def ingest_document(
    store: Store,
    *,
    page: DiscoveredPage,
    doc: PageDocument,
    pid: str,
    ctx: PageContext,
    run_id: int,
    stats: RunStats,
    batch: NoteBatch,
    etag: str | None,
    last_modified: str | None,
    content_hash: str,
    key: str | None = None,
    override_items: list[ChangeItem] | None = None,
) -> str:
    """Diff against the previous version, record changes, store the page and its note."""
    key = key or page_key(page.source_id, page.cdn_source)
    existing = store.get_page(key)
    doc.page_id = pid
    previous = previous_document_snapshot(store, page_id=pid, page_key=key)
    diff = ctx.diff or default_diff
    change_set = diff(key, previous, doc)
    if previous is not None:
        prev_parser = stored_parser_version(store, page_key=key)
        if prev_parser and prev_parser != PARSER_VERSION:
            for item in change_set.items:
                if item.origin == "upstream":
                    item.origin = "parser_upgrade"
    if override_items is not None and previous is not None:
        # A stronger detector has classified this operation; its items replace the native
        # structured ones, and prose and description items are kept.
        keep = [i for i in change_set.items if i.category in ("prose", "description", "content")]
        change_set.items = [*override_items, *keep]
    record_changes(store, stats, run_id, key, change_set, source_id=page.source_id)

    store.upsert_page(
        key,
        source_id=page.source_id,
        cdn_source=page.cdn_source,
        portal_url=page.portal_url,
        display_name=page.display_name,
        etag=etag,
        last_modified=last_modified,
        content_hash=content_hash,
        content_changed=not existing or existing["content_hash"] != content_hash,
        page_id=pid,
    )
    rel = emit_note(
        store,
        page=page,
        doc=doc,
        pid=pid,
        key=key,
        ctx=ctx,
        run_id=run_id,
        batch=batch,
        stats=stats,
    )
    from apiripple.relations.extract import extract_relations

    store.replace_doc_relations(pid, extract_relations(doc))
    stats.pages_ok += 1
    return rel


def reuse_stored_document(
    store: Store,
    *,
    page: DiscoveredPage,
    pid: str,
    key: str,
    ctx: PageContext,
    run_id: int,
    stats: RunStats,
    batch: NoteBatch,
) -> bool:
    """Write the stored version of a page into the batch again (304 or a failed fetch).

    Returns ``False`` when there is no stored version to reuse.
    """
    snap = current_document_model(store, page_id=pid, page_key=key)
    if not snap:
        return False
    doc = PageDocument.model_validate(snap)
    doc.page_id = pid
    emit_note(
        store,
        page=page,
        doc=doc,
        pid=pid,
        key=key,
        ctx=ctx,
        run_id=run_id,
        batch=batch,
        stats=stats,
    )
    return True


def ingest_bundle(
    store: Store,
    *,
    bundle: Any,
    page_ids: dict[str, str],
    ctx: PageContext,
    run_id: int,
    stats: RunStats,
    batch: NoteBatch,
) -> None:
    """Ingest every document read out of one file. An unchanged document is a 304 in effect."""
    for doc, artifact in zip(bundle.documents, bundle.artifacts, strict=True):
        stats.pages_total += 1
        key = page_key(artifact.source_id, artifact.cdn_source)
        pid = page_ids.get(artifact.cdn_source) or artifact.url_path
        existing = store.get_page(key)
        unchanged = bool(existing and existing["content_hash"] == doc.content_hash)
        ingest_document(
            store,
            page=artifact,
            doc=doc,
            pid=pid,
            ctx=ctx,
            run_id=run_id,
            stats=stats,
            batch=batch,
            key=key,
            etag=None,
            last_modified=None,
            content_hash=doc.content_hash,
            override_items=bundle.classified.get(key),
        )
        if unchanged:
            stats.pages_ok -= 1
            stats.pages_not_modified += 1


def reuse_stored_pages(
    store: Store,
    *,
    pages: list[DiscoveredPage],
    page_ids: dict[str, str],
    ctx: PageContext,
    run_id: int,
    stats: RunStats,
    batch: NoteBatch,
) -> None:
    """The file did not change: write every stored document of the source into the batch again."""
    for page in pages:
        stats.pages_total += 1
        stats.pages_not_modified += 1
        key = page_key(page.source_id, page.cdn_source)
        reuse_stored_document(
            store,
            page=page,
            pid=page_ids[page.cdn_source],
            key=key,
            ctx=ctx,
            run_id=run_id,
            stats=stats,
            batch=batch,
        )
