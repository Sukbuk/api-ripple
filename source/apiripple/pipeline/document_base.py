from __future__ import annotations

from typing import Any

from apiripple.store.db import Store


def stored_parser_version(store: Store, *, page_key: str) -> str | None:
    """Parser version on the page's current stored document, if any."""
    with store.connect() as conn:
        row = conn.execute(
            """
            SELECT d.parser_version
            FROM page_registry r
            JOIN page_versions v ON v.id = r.current_version_id
            JOIN documents d ON d.content_hash = v.content_hash
            WHERE r.page_key = ?
            """,
            (page_key,),
        ).fetchone()
    return str(row["parser_version"]) if row and row["parser_version"] else None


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
