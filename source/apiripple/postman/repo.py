"""Storage for saved collection definitions, and the reads the builder and the catalogue need."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from typing import Any

from apiripple.postman.models import CollectionSpec, ItemSpec, VariableSpec
from apiripple.store.db import Store, escape_like, utc_now_iso

MAX_PAGE = 200


class DuplicateName(ValueError):
    pass


# A page is missing when it is not in the registry, was removed, or has no current version.
_ITEM_STATE = """
    SELECT i.collection_id, i.page_id, i.exported_content_hash, r.status,
           v.content_hash AS current_hash
    FROM postman_collection_items i
    LEFT JOIN page_registry r ON r.page_id = i.page_id
    LEFT JOIN page_versions v ON v.id = r.current_version_id
"""


_PAGE_COLUMNS = (
    "SELECT r.page_id, r.source_id, "
    "json_extract(d.model_json, '$.api_title') AS api_title, "
    "json_extract(d.model_json, '$.display_name') AS title, "
    "json_extract(d.model_json, '$.endpoint.method') AS method, "
    "json_extract(d.model_json, '$.endpoint.resource_url') AS path, "
    "json_extract(d.model_json, '$.endpoint.auth_context') AS auth_context, "
    "json_extract(d.model_json, '$.endpoint.scopes') AS scopes "
)
_PAGE_JOIN = (
    "FROM page_registry r JOIN page_versions v ON v.id = r.current_version_id "
    "JOIN documents d ON d.content_hash = v.content_hash "
)


def _page_row(row: sqlite3.Row) -> dict[str, Any]:
    return {**dict(row), "scopes": json.loads(row["scopes"]) if row["scopes"] else []}


def _state(row: sqlite3.Row) -> str:
    if row["current_hash"] is None or row["status"] == "removed":
        return "missing"
    exported = row["exported_content_hash"]
    if exported is not None and exported != row["current_hash"]:
        return "changed"
    return "ok"


def _settings(spec: CollectionSpec) -> str:
    return json.dumps(
        {
            "folder_strategy": spec.folder_strategy,
            "auth": spec.auth,
            "chain_ids": spec.chain_ids,
            "variables": [v.model_dump(mode="json") for v in spec.variables],
        }
    )


class PostmanRepo:
    def __init__(self, store: Store) -> None:
        self.store = store

    # -- definitions --------------------------------------------------------------------------

    def list(self) -> list[dict[str, Any]]:
        with self.store.connect() as conn:
            collections = conn.execute(
                "SELECT id, name, description, created_at, updated_at, last_exported_at "
                "FROM postman_collections ORDER BY name COLLATE NOCASE"
            ).fetchall()
            counts: dict[int, dict[str, int]] = {}
            for row in conn.execute(_ITEM_STATE):
                bucket = counts.setdefault(
                    row["collection_id"], {"items": 0, "changed": 0, "missing": 0}
                )
                bucket["items"] += 1
                state = _state(row)
                if state != "ok":
                    bucket[state] += 1
        return [
            {**dict(c), **counts.get(c["id"], {"items": 0, "changed": 0, "missing": 0})}
            for c in collections
        ]

    def attention(self) -> list[dict[str, Any]]:
        """Saved collections with a changed or removed page, each with a fingerprint of exactly
        which pages and versions, so a notification is sent once per state, not once per check."""
        with self.store.connect() as conn:
            names = {
                r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM postman_collections")
            }
            rows = conn.execute(_ITEM_STATE).fetchall()
        found: dict[int, dict[str, Any]] = {}
        for row in rows:
            state = _state(row)
            if state == "ok" or row["collection_id"] not in names:
                continue
            entry = found.setdefault(
                row["collection_id"],
                {
                    "id": row["collection_id"],
                    "name": names[row["collection_id"]],
                    "changed": 0,
                    "missing": 0,
                    "parts": [],
                },
            )
            entry[state] += 1
            entry["parts"].append(f"{row['page_id']}:{state}:{row['current_hash']}")
        out = []
        for entry in found.values():
            parts = sorted(entry.pop("parts"))
            entry["fingerprint"] = hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]
            out.append(entry)
        return sorted(out, key=lambda e: e["id"])

    def get(self, collection_id: int) -> dict[str, Any] | None:
        """The definition, with each item's state, or None."""
        with self.store.connect() as conn:
            row = conn.execute(
                "SELECT * FROM postman_collections WHERE id = ?", (collection_id,)
            ).fetchone()
            if row is None:
                return None
            items = conn.execute(
                "SELECT i.page_id, i.folder_override, i.name_override, i.exported_content_hash, "
                "r.status, v.content_hash AS current_hash "
                "FROM postman_collection_items i "
                "LEFT JOIN page_registry r ON r.page_id = i.page_id "
                "LEFT JOIN page_versions v ON v.id = r.current_version_id "
                "WHERE i.collection_id = ? ORDER BY i.position",
                (collection_id,),
            ).fetchall()
        settings = json.loads(row["settings_json"] or "{}")
        return {
            "id": row["id"],
            "name": row["name"],
            "description": row["description"],
            "folder_strategy": settings.get("folder_strategy", "by_api_resource"),
            "auth": settings.get("auth", "auto"),
            "chain_ids": bool(settings.get("chain_ids", False)),
            "variables": settings.get("variables", []),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "last_exported_at": row["last_exported_at"],
            "items": [
                {
                    "page_id": i["page_id"],
                    "folder": i["folder_override"],
                    "name": i["name_override"],
                    "state": _state(i),
                }
                for i in items
            ],
        }

    def spec_of(self, collection_id: int) -> CollectionSpec | None:
        found = self.get(collection_id)
        if found is None:
            return None
        return CollectionSpec(
            name=found["name"],
            description=found["description"],
            folder_strategy=found["folder_strategy"],
            auth=found["auth"],
            chain_ids=found["chain_ids"],
            variables=[VariableSpec(**v) for v in found["variables"]],
            items=[
                ItemSpec(page_id=i["page_id"], folder=i["folder"], name=i["name"])
                for i in found["items"]
            ],
        )

    def create(self, spec: CollectionSpec) -> int:
        now = utc_now_iso()
        try:
            with self.store.connect() as conn:
                cur = conn.execute(
                    "INSERT INTO postman_collections "
                    "(name, description, settings_json, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (spec.name, spec.description, _settings(spec), now, now),
                )
                collection_id = int(cur.lastrowid or 0)
                self._write_items(conn, collection_id, spec.items, {})
        except sqlite3.IntegrityError as exc:
            raise DuplicateName(f"A collection named '{spec.name}' already exists") from exc
        return collection_id

    def replace(self, collection_id: int, spec: CollectionSpec) -> bool:
        """Replace the definition; items that stay keep the version they were exported at."""
        try:
            with self.store.connect() as conn:
                if not conn.execute(
                    "SELECT 1 FROM postman_collections WHERE id = ?", (collection_id,)
                ).fetchone():
                    return False
                exported = {
                    r["page_id"]: r["exported_content_hash"]
                    for r in conn.execute(
                        "SELECT page_id, exported_content_hash FROM postman_collection_items "
                        "WHERE collection_id = ?",
                        (collection_id,),
                    )
                }
                conn.execute(
                    "UPDATE postman_collections SET name = ?, description = ?, settings_json = ?, "
                    "updated_at = ? WHERE id = ?",
                    (spec.name, spec.description, _settings(spec), utc_now_iso(), collection_id),
                )
                conn.execute(
                    "DELETE FROM postman_collection_items WHERE collection_id = ?", (collection_id,)
                )
                self._write_items(conn, collection_id, spec.items, exported)
        except sqlite3.IntegrityError as exc:
            raise DuplicateName(f"A collection named '{spec.name}' already exists") from exc
        return True

    @staticmethod
    def _write_items(
        conn: sqlite3.Connection,
        collection_id: int,
        items: list[ItemSpec],
        exported: dict[str, str | None],
    ) -> None:
        conn.executemany(
            "INSERT INTO postman_collection_items (collection_id, page_id, position, "
            "folder_override, name_override, exported_content_hash) VALUES (?, ?, ?, ?, ?, ?)",
            [
                (collection_id, i.page_id, n, i.folder, i.name, exported.get(i.page_id))
                for n, i in enumerate(items)
            ],
        )

    def delete(self, collection_id: int) -> bool:
        with self.store.connect() as conn:
            conn.execute(
                "DELETE FROM postman_collection_items WHERE collection_id = ?", (collection_id,)
            )
            cur = conn.execute("DELETE FROM postman_collections WHERE id = ?", (collection_id,))
            return cur.rowcount > 0

    def mark_exported(self, collection_id: int, page_ids: list[str]) -> None:
        """Record the version of each exported page, so later changes can be told apart."""
        with self.store.connect() as conn:
            conn.execute(
                "UPDATE postman_collections SET last_exported_at = ? WHERE id = ?",
                (utc_now_iso(), collection_id),
            )
            for chunk in _chunks(page_ids, 400):
                conn.execute(
                    "UPDATE postman_collection_items SET exported_content_hash = ("
                    "SELECT v.content_hash FROM page_registry r "
                    "JOIN page_versions v ON v.id = r.current_version_id "
                    "WHERE r.page_id = postman_collection_items.page_id) "
                    f"WHERE collection_id = ? AND page_id IN ({_marks(chunk)})",
                    (collection_id, *chunk),
                )

    # -- reads for the builder and the catalogue ----------------------------------------------

    def documents(self, page_ids: list[str]) -> dict[str, dict[str, Any]]:
        """Stored model of each page's current version, for the pages that have one."""
        found: dict[str, dict[str, Any]] = {}
        with self.store.connect() as conn:
            for chunk in _chunks(page_ids, 400):
                rows = conn.execute(
                    "SELECT r.page_id, d.model_json FROM page_registry r "
                    "JOIN page_versions v ON v.id = r.current_version_id "
                    "JOIN documents d ON d.content_hash = v.content_hash "
                    f"WHERE r.status != 'removed' AND r.page_id IN ({_marks(chunk)})",
                    chunk,
                ).fetchall()
                found.update(
                    {r["page_id"]: json.loads(r["model_json"]) for r in rows if r["model_json"]}
                )
        return found

    def catalogue(
        self,
        *,
        q: str = "",
        source_id: str = "",
        method: str = "",
        auth: str = "",
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        """HTTP endpoints across every source: what the builder lets a user pick from."""
        where = ["r.status != 'removed'", "r.kind = 'http_reference'"]
        params: list[Any] = []
        if source_id:
            where.append("r.source_id = ?")
            params.append(source_id)
        if method:
            where.append("json_extract(d.model_json, '$.endpoint.method') = ?")
            params.append(method.upper())
        if auth:
            where.append(
                "lower(json_extract(d.model_json, '$.endpoint.auth_context')) LIKE ? ESCAPE '\\'"
            )
            params.append(f"%{escape_like(auth.lower())}%")
        if q.strip():
            like = f"%{escape_like(q.strip().lower())}%"
            where.append(
                "(lower(json_extract(d.model_json, '$.display_name')) LIKE ? ESCAPE '\\' "
                "OR lower(json_extract(d.model_json, '$.endpoint.resource_url')) "
                "LIKE ? ESCAPE '\\' "
                "OR lower(json_extract(d.model_json, '$.api_title')) LIKE ? ESCAPE '\\')"
            )
            params += [like] * 3
        base = _PAGE_JOIN + "WHERE " + " AND ".join(where)
        limit = max(1, min(limit, MAX_PAGE))
        with self.store.connect() as conn:
            total = conn.execute(f"SELECT COUNT(*) {base}", params).fetchone()[0]
            rows = conn.execute(
                f"{_PAGE_COLUMNS}{base} ORDER BY r.source_id, r.page_id LIMIT ? OFFSET ?",
                [*params, limit, max(0, offset)],
            ).fetchall()
        items = [_page_row(r) for r in rows]
        return {"items": items, "total": total, "limit": limit, "offset": max(0, offset)}

    def pages(self, page_ids: list[str]) -> dict[str, dict[str, Any]]:
        """Catalogue-shaped rows for given page ids (to show a saved basket)."""
        out: dict[str, dict[str, Any]] = {}
        with self.store.connect() as conn:
            for chunk in _chunks(page_ids, 400):
                rows = conn.execute(
                    f"{_PAGE_COLUMNS}{_PAGE_JOIN}WHERE r.page_id IN ({_marks(chunk)})",
                    chunk,
                ).fetchall()
                out.update({r["page_id"]: _page_row(r) for r in rows})
        return out


def _marks(values: list[str]) -> str:
    return ",".join("?" for _ in values)


def _chunks(values: list[str], size: int) -> list[list[str]]:
    return [values[i : i + size] for i in range(0, len(values), size)] or []
