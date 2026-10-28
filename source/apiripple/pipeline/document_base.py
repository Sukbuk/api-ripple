from __future__ import annotations

from typing import Any

from apiripple.store.db import Store


def current_document_model(
    store: Store, *, page_id: str | None, page_key: str
) -> dict[str, Any] | None:
    """Current parsed model of a page, or None for a page seen for the first time.

    ``page_key`` wins over ``page_id`` (same rule as the registry).
    """
    return store.current_document(page_key=page_key) or (
        store.current_document(page_id=page_id) if page_id else None
    )


# Diff base: the model the page had before this run.
previous_document_snapshot = current_document_model
