"""v6 PR3: customer records (sources + manifest) for triage and briefs."""

from __future__ import annotations

import json
import re
import secrets
from typing import Any

from apiripple.postman.repo import PostmanRepo
from apiripple.store.db import Store, utc_now_iso

_BAD_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_MAX_NAME = 120
_MANIFEST_KEYS = (
    "sources",
    "page_ids",
    "page_keys",
    "entity_refs",
    "path_prefixes",
    "scopes",
    "methods",
)


class CustomerError(ValueError):
    pass


def _parse_json(raw: str, fallback: Any) -> Any:
    try:
        return json.loads(raw or "")
    except json.JSONDecodeError:
        return fallback


def _clean_manifest(raw: dict[str, Any] | None) -> dict[str, list[str]]:
    data = raw or {}
    out: dict[str, list[str]] = {}
    unknown = set(data) - set(_MANIFEST_KEYS)
    if unknown:
        raise CustomerError(f"Unknown manifest keys: {', '.join(sorted(unknown))}")
    for key in _MANIFEST_KEYS:
        values = data.get(key) or []
        if not isinstance(values, list):
            raise CustomerError(f"manifest.{key} must be a list")
        out[key] = sorted({str(v).strip() for v in values if str(v).strip()})
    return out


def _row(row: Any) -> dict[str, Any]:
    item = dict(row)
    item["source_ids"] = _parse_json(item.pop("source_ids_json"), [])
    item["manifest"] = _clean_manifest(_parse_json(item.pop("manifest_json"), {}))
    return item


def list_customers(store: Store) -> list[dict[str, Any]]:
    with store.connect() as conn:
        rows = conn.execute("SELECT * FROM customers ORDER BY name COLLATE NOCASE").fetchall()
    return [_row(r) for r in rows]


def get_customer(store: Store, customer_id: str) -> dict[str, Any] | None:
    with store.connect() as conn:
        row = conn.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
    return _row(row) if row else None


def create_customer(
    store: Store,
    name: str,
    *,
    source_ids: list[str] | None = None,
    manifest: dict[str, Any] | None = None,
) -> dict[str, Any]:
    name = name.strip()
    if not name or len(name) > _MAX_NAME or _BAD_NAME.search(name):
        raise CustomerError("Name is required, at most 120 characters, with no path characters")
    sources = sorted({str(s).strip() for s in (source_ids or []) if str(s).strip()})
    cleaned_manifest = _clean_manifest(manifest)
    if cleaned_manifest.get("sources"):
        sources = sorted(set(sources) | set(cleaned_manifest["sources"]))
    cid = secrets.token_hex(8)
    now = utc_now_iso()
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO customers (id, name, source_ids_json, manifest_json, "
            "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (cid, name, json.dumps(sources), json.dumps(cleaned_manifest), now, now),
        )
    created = get_customer(store, cid)
    assert created is not None
    return created


def update_customer(
    store: Store,
    customer_id: str,
    *,
    name: str | None = None,
    source_ids: list[str] | None = None,
    manifest: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    current = get_customer(store, customer_id)
    if current is None:
        return None
    new_name = current["name"] if name is None else name.strip()
    if not new_name or len(new_name) > _MAX_NAME or _BAD_NAME.search(new_name):
        raise CustomerError("Name is required, at most 120 characters, with no path characters")
    if source_ids is None:
        sources = current["source_ids"]
    else:
        sources = sorted({str(s).strip() for s in source_ids if str(s).strip()})
    cleaned_manifest = current["manifest"] if manifest is None else _clean_manifest(manifest)
    if cleaned_manifest.get("sources"):
        sources = sorted(set(sources) | set(cleaned_manifest["sources"]))
    now = utc_now_iso()
    with store.connect() as conn:
        conn.execute(
            "UPDATE customers SET name = ?, source_ids_json = ?, manifest_json = ?, updated_at = ? "
            "WHERE id = ?",
            (new_name, json.dumps(sources), json.dumps(cleaned_manifest), now, customer_id),
        )
    return get_customer(store, customer_id)


def delete_customer(store: Store, customer_id: str) -> bool:
    with store.connect() as conn:
        cur = conn.execute("DELETE FROM customers WHERE id = ?", (customer_id,))
        return cur.rowcount > 0


def import_manifest_from_postman(
    store: Store, customer_id: str, collection_id: int
) -> dict[str, Any]:
    """Replace the customer manifest from a saved Postman collection definition."""
    current = get_customer(store, customer_id)
    if current is None:
        raise CustomerError("Customer not found")
    if PostmanRepo(store).get(collection_id) is None:
        raise CustomerError("Postman collection not found")
    with store.connect() as conn:
        rows = conn.execute(
            """
            SELECT i.page_id, r.page_key, r.source_id,
                   json_extract(d.model_json, '$.endpoint.method') AS method,
                   json_extract(d.model_json, '$.endpoint.resource_url') AS path,
                   json_extract(d.model_json, '$.endpoint.scopes') AS scopes
            FROM postman_collection_items i
            LEFT JOIN page_registry r ON r.page_id = i.page_id
            LEFT JOIN page_versions v ON v.id = r.current_version_id
            LEFT JOIN documents d ON d.content_hash = v.content_hash
            WHERE i.collection_id = ?
            ORDER BY i.position
            """,
            (collection_id,),
        ).fetchall()
    page_ids: list[str] = []
    page_keys: list[str] = []
    path_prefixes: list[str] = []
    methods: list[str] = []
    scopes: list[str] = []
    sources: set[str] = set(current["source_ids"])
    for row in rows:
        pid = str(row["page_id"] or "").strip()
        if pid:
            page_ids.append(pid)
        pkey = str(row["page_key"] or "").strip()
        if pkey:
            page_keys.append(pkey)
        sid = str(row["source_id"] or "").strip()
        if sid:
            sources.add(sid)
        path = str(row["path"] or "").strip()
        if path:
            path_prefixes.append(path)
        method = str(row["method"] or "").strip().upper()
        if method:
            methods.append(method)
        raw_scopes = row["scopes"]
        if raw_scopes:
            try:
                parsed = json.loads(raw_scopes)
            except json.JSONDecodeError:
                parsed = []
            if isinstance(parsed, list):
                scopes.extend(str(s) for s in parsed if str(s).strip())
    manifest = _clean_manifest(
        {
            "sources": sorted(sources),
            "page_ids": sorted(set(page_ids)),
            "page_keys": sorted(set(page_keys)),
            "path_prefixes": sorted(set(path_prefixes)),
            "methods": sorted(set(methods)),
            "scopes": sorted(set(scopes)),
            "entity_refs": [],
        }
    )
    return (
        update_customer(store, customer_id, source_ids=sorted(sources), manifest=manifest)
        or current
    )
