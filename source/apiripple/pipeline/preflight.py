from __future__ import annotations

from apiripple.store.db import Store


class LegacyDocumentsError(RuntimeError):
    """The database still keeps some pages only in the retired ``snapshots`` table."""


def require_documents_for_known_pages(store: Store) -> None:
    """
    Refuse to sync or reparse when a known page has no current document.

    Without a document the 304 path would skip the page and the vault writer could archive its
    note, so the old data has to be backfilled first (``apiripple migrate v2``).
    """
    missing = store.pages_missing_document()
    if missing:
        raise LegacyDocumentsError(
            f"{len(missing)} page(s) have a legacy snapshot but no document "
            f"(first: {missing[0]}). Run `apiripple migrate v2` first."
        )
