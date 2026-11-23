"""Coaching source adapter: normalized HTTP pages from the APIRipple store."""

from __future__ import annotations

from typing import Any

from apiripple.parse.models import PageDocument
from apiripple.postman.repo import PostmanRepo
from apiripple.store.db import Store


class CoachingSourceAdapter:
    def __init__(self, store: Store) -> None:
        self._postman = PostmanRepo(store)

    def page_documents(self, page_ids: list[str]) -> dict[str, PageDocument]:
        raw = self._postman.documents(page_ids)
        out: dict[str, PageDocument] = {}
        for page_id, model in raw.items():
            try:
                out[page_id] = PageDocument.model_validate(model)
            except Exception:  # noqa: BLE001 — skip malformed rows
                continue
        return out

    def ordered_page_ids(
        self, *, page_ids: list[str], postman_collection_id: int | None
    ) -> list[str]:
        if postman_collection_id is None:
            return list(page_ids)
        with self._postman.store.connect() as conn:
            rows = conn.execute(
                "SELECT page_id FROM postman_collection_items WHERE collection_id = ? "
                "ORDER BY position",
                (postman_collection_id,),
            ).fetchall()
        order = [r["page_id"] for r in rows]
        chosen = {p for p in page_ids}
        filtered = [p for p in order if p in chosen]
        for p in page_ids:
            if p not in filtered:
                filtered.append(p)
        return filtered

    def catalogue_endpoints(
        self,
        *,
        q: str = "",
        source_id: str = "",
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        return self._postman.catalogue(
            q=q, source_id=source_id, method="", auth="", limit=limit, offset=offset
        )