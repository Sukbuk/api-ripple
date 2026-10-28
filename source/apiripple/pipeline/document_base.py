from __future__ import annotations

from typing import Any

from apiripple.store.db import Store


def previous_document_snapshot(store: Store, *, page_id: str | None, page_key: str) -> dict[str, Any] | None:
    """Diff base: latest ``documents`` row for ``page_id``, else legacy snapshot (M2 cut-over)."""
    if page_id:
        version = store.get_page_version(page_id)
        if version and version.get("content_hash"):
            doc = store.get_document_model_json(version["content_hash"])
            if doc:
                return doc
    return store.latest_snapshot(page_key)
