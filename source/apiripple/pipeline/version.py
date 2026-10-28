from __future__ import annotations

from apiripple.parse.models import PageDocument
from apiripple.pipeline.constants import PARSER_VERSION, RENDER_VERSION
from apiripple.pipeline.normalize import normalized_document_hash
from apiripple.store.db import Store, utc_now_iso


def persist_page_version(
    store: Store,
    *,
    page_id: str,
    page_key: str,
    source_id: str,
    doc: PageDocument,
    run_id: int,
    markdown: str,
    note_path: str | None = None,
) -> int | None:
    """
    Upsert ``documents`` and append ``page_versions`` when normalized content changes.
    Returns new ``page_versions.id`` or None when unchanged.
    """
    norm = normalized_document_hash(doc)
    model = doc.model_dump(mode="json")
    content_hash = doc.content_hash
    return store.record_page_version(
        page_id=page_id,
        page_key=page_key,
        source_id=source_id,
        content_hash=content_hash,
        parser_version=PARSER_VERSION,
        model_json=model,
        normalized_hash=norm,
        run_id=run_id,
        markdown=markdown,
        render_version=RENDER_VERSION,
        note_path=note_path,
        kind=doc.kind.value,
    )
