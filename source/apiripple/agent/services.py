"""Read-only query services shared by the MCP tools.

Every function takes a ``Store`` and returns plain JSON-ready data. Nothing here writes to the
database or the vault. Results carry a ``citations`` list so an agent can say where a fact came
from: the note path, the portal URL and the version number.
"""

from __future__ import annotations

import json
from typing import Any

from apiripple.diff.text import unified_markdown_diff
from apiripple.registry.repo import RegistryRepo
from apiripple.store.db import Store, escape_like

MAX_LIMIT = 50
_MODEL_LIKE_CAP = 2000

_DOC_SELECT = """
    SELECT r.page_id, r.source_id, s.domain_id, r.kind, r.note_path, pg.display_name,
           pg.portal_url, v.version_no, v.markdown, d.model_json
    FROM page_registry r
    JOIN sources s ON s.id = r.source_id
    LEFT JOIN pages pg ON pg.page_key = r.page_key
    LEFT JOIN page_versions v ON v.id = r.current_version_id
    LEFT JOIN documents d ON d.content_hash = v.content_hash
    WHERE r.status != 'removed'
"""


def _cap(limit: int | None, default: int = 20) -> int:
    return max(1, min(int(limit if limit is not None else default), MAX_LIMIT))


def _citation(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "page_id": row.get("page_id"),
        "title": row.get("display_name"),
        "note_path": row.get("note_path"),
        "portal_url": row.get("portal_url"),
        "version_no": row.get("version_no"),
    }


def doc_rows(
    store: Store,
    *,
    domain_id: str | None = None,
    source_id: str | None = None,
    page_id: str | None = None,
    model_like: str | None = None,
    name_like: str | None = None,
    limit: int = _MODEL_LIKE_CAP,
) -> list[dict[str, Any]]:
    """Live documents with their current version, in a stable order."""
    sql = _DOC_SELECT
    params: list[Any] = []
    if domain_id:
        sql += " AND s.domain_id = ?"
        params.append(domain_id)
    if source_id:
        sql += " AND r.source_id = ?"
        params.append(source_id)
    if page_id:
        sql += " AND r.page_id = ?"
        params.append(page_id)
    if model_like:
        sql += " AND d.model_json LIKE ? ESCAPE '\\'"
        params.append(f"%{escape_like(model_like)}%")
    if name_like:
        sql += " AND (pg.display_name LIKE ? ESCAPE '\\' OR r.note_path LIKE ? ESCAPE '\\')"
        params += [f"%{escape_like(name_like)}%"] * 2
    sql += " ORDER BY r.page_id LIMIT ?"
    params.append(limit)
    with store.connect() as conn:
        rows = [dict(r) for r in conn.execute(sql, params)]
    for row in rows:
        raw = row.pop("model_json")
        row["model"] = json.loads(raw) if raw else None
    return rows


def list_domains(store: Store) -> list[dict[str, Any]]:
    return RegistryRepo(store).list_domains()


def list_sources(store: Store, domain_id: str | None = None) -> list[dict[str, Any]]:
    return RegistryRepo(store).list_sources(domain_id=domain_id)


def list_changes(
    store: Store,
    *,
    limit: int = 20,
    offset: int = 0,
    run_id: int | None = None,
    change_type: str | None = None,
    source_id: str | None = None,
    severity: str | None = None,
    q: str | None = None,
    risk: str | None = None,
    since: str | None = None,
) -> dict[str, Any]:
    """The same payload as ``GET /api/changes``, plus ``citations`` for the rows returned."""
    page = store.list_changes(
        limit=_cap(limit),
        offset=offset,
        run_id=run_id,
        change_type=change_type or None,
        source_id=source_id or None,
        severity=severity or None,
        q=q,
        risk=risk or None,
        since=since or None,
    )
    citations = [
        {
            "change_id": item["id"],
            "run_id": item["run_id"],
            "page_id": item.get("page_id"),
            "title": item.get("display_name"),
            "note_path": item.get("note_path"),
            "portal_url": item.get("portal_url"),
        }
        for item in page["items"]
    ]
    return {**page, "citations": citations}


def search_docs(
    store: Store,
    query: str,
    *,
    domain_id: str | None = None,
    source_id: str | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    term = query.strip()[:120]
    if not term:
        return {"query": term, "results": [], "citations": []}
    cap = _cap(limit, 10)
    seen: dict[str, dict[str, Any]] = {}
    for rank, kwargs in enumerate(({"name_like": term}, {"model_like": term})):
        for row in doc_rows(store, domain_id=domain_id, source_id=source_id, **kwargs):
            seen.setdefault(row["page_id"], {**row, "rank": rank})
    ordered = sorted(
        seen.values(), key=lambda r: (r["rank"], r["display_name"] or "", r["page_id"])
    )
    results = [
        {
            "page_id": row["page_id"],
            "title": row["display_name"],
            "kind": row["kind"],
            "source_id": row["source_id"],
            "domain_id": row["domain_id"],
            "match": "title" if row["rank"] == 0 else "content",
            "citation": _citation(row),
        }
        for row in ordered[:cap]
    ]
    return {"query": term, "results": results, "citations": [r["citation"] for r in results]}


def get_document(store: Store, page_id: str, *, max_chars: int = 20000) -> dict[str, Any] | None:
    rows = doc_rows(store, page_id=page_id, limit=1)
    if not rows:
        return None
    row = rows[0]
    markdown = row.get("markdown") or ""
    cap = max(1, min(max_chars, 100000))
    return {
        "page_id": row["page_id"],
        "title": row["display_name"],
        "kind": row["kind"],
        "source_id": row["source_id"],
        "domain_id": row["domain_id"],
        "markdown": markdown[:cap],
        "truncated": len(markdown) > cap,
        "citations": [_citation(row)],
    }


def _endpoint(row: dict[str, Any]) -> dict[str, Any] | None:
    return (row.get("model") or {}).get("endpoint") or None


def _endpoint_view(row: dict[str, Any]) -> dict[str, Any]:
    ep = _endpoint(row) or {}
    return {
        "page_id": row["page_id"],
        "title": row["display_name"],
        "method": ep.get("method", ""),
        "resource_url": ep.get("resource_url", ""),
        "scopes": ep.get("scopes", []),
        "auth_context": ep.get("auth_context", ""),
        "uri_parameters": [p.get("name") for p in ep.get("uri_parameters", [])],
        "body_parameters": [p.get("name") for p in ep.get("body_parameters", [])],
        "status_codes": [s.get("code") for s in ep.get("status_codes", [])],
        "source_id": row["source_id"],
        "domain_id": row["domain_id"],
        "citation": _citation(row),
    }


def get_endpoint(
    store: Store, path: str, *, method: str | None = None, domain_id: str | None = None
) -> dict[str, Any]:
    wanted = method.upper() if method else ""
    results = []
    for row in doc_rows(store, domain_id=domain_id, model_like=path):
        ep = _endpoint(row)
        if not ep or path.lower() not in str(ep.get("resource_url", "")).lower():
            continue
        if wanted and str(ep.get("method", "")).upper() != wanted:
            continue
        results.append(_endpoint_view(row))
    results = results[:MAX_LIMIT]
    return {"path": path, "results": results, "citations": [r["citation"] for r in results]}


def find_by_scope(
    store: Store, scope: str, *, domain_id: str | None = None, limit: int = 20
) -> dict[str, Any]:
    needle = scope.strip()
    results = []
    for row in doc_rows(store, domain_id=domain_id, model_like=needle) if needle else []:
        ep = _endpoint(row)
        if ep and needle in (ep.get("scopes") or []):
            results.append(_endpoint_view(row))
    results = results[: _cap(limit)]
    return {"scope": needle, "results": results, "citations": [r["citation"] for r in results]}


def diff_document(
    store: Store,
    page_id: str,
    *,
    from_version: int | None = None,
    to_version: int | None = None,
) -> dict[str, Any] | None:
    numbers = sorted(int(v["version_no"]) for v in store.list_page_versions(page_id, limit=100))
    if not numbers:
        return None
    to_no = to_version if to_version is not None else numbers[-1]
    if from_version is None:
        earlier = [n for n in numbers if n < to_no]
        from_version = earlier[-1] if earlier else None
    after = store.get_page_version(page_id, to_no)
    before = store.get_page_version(page_id, from_version) if from_version else None
    if not after or (from_version and not before):
        return None
    rows = doc_rows(store, page_id=page_id, limit=1)
    cite = _citation(rows[0]) if rows else {"page_id": page_id}
    diff = ""
    if before:
        diff = unified_markdown_diff(before.get("markdown") or "", after.get("markdown") or "")
    return {
        "page_id": page_id,
        "from_version": from_version,
        "to_version": to_no,
        "evidence_available": before is not None,
        "unified_diff": diff,
        "citations": [{**cite, "version_no": to_no}],
    }


def resolve_url(store: Store, url: str) -> dict[str, Any]:
    """Map a portal or resource URL to the stored documents that describe it."""
    target = url.strip().split("#", 1)[0].rstrip("/")
    results = []
    for row in doc_rows(store, model_like=target.rsplit("/", 1)[-1] or target):
        ep = _endpoint(row) or {}
        known = {
            str(row.get("portal_url") or "").split("#", 1)[0].rstrip("/"),
            str(ep.get("resource_url") or "").rstrip("/"),
        }
        if target in known:
            results.append(
                {
                    "page_id": row["page_id"],
                    "title": row["display_name"],
                    "kind": row["kind"],
                    "citation": _citation(row),
                }
            )
    return {"url": url, "results": results, "citations": [r["citation"] for r in results]}


MAX_POSTMAN_PAGES = 100


def build_postman_collection(
    store: Store,
    page_ids: list[str],
    *,
    name: str,
    auth: str = "auto",
    folder_strategy: str = "by_api_resource",
    chain_ids: bool = False,
) -> dict[str, Any]:
    """Build a Postman collection and environment from endpoint pages, and return them.

    Nothing is saved and nothing is marked as downloaded. Raises ``ValueError`` (a message the
    caller can show) for a bad selection, an unknown option or a build problem.
    """
    from pydantic import ValidationError

    from apiripple.postman import CollectionSpec, ItemSpec, build
    from apiripple.postman.repo import PostmanRepo

    if not page_ids or len(page_ids) > MAX_POSTMAN_PAGES:
        raise ValueError(f"page_ids needs 1 to {MAX_POSTMAN_PAGES} page ids")
    if not all(isinstance(p, str) and p for p in page_ids):
        raise ValueError("page_ids must be a list of page id strings")
    try:
        spec = CollectionSpec(
            name=name,
            auth=auth,  # type: ignore[arg-type]
            folder_strategy=folder_strategy,  # type: ignore[arg-type]
            chain_ids=chain_ids,
            items=[ItemSpec(page_id=p) for p in page_ids],
        )
    except ValidationError as exc:
        raise ValueError("; ".join(e["msg"] for e in exc.errors(include_input=False))) from exc
    result = build(spec, PostmanRepo(store).documents(page_ids))
    return {
        "collection": result.collection,
        "environment": result.environment,
        "warnings": result.warnings,
        "missing": result.missing,
        "summary": {k: v for k, v in result.summary.items() if k != "variables"},
    }
