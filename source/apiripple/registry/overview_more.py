"""Read models for the global Overview, Documents tab and Runs screens (UX4-1, UX4-8, UX4-9)."""

from __future__ import annotations

import json
from typing import Any

from apiripple.health.sync_health import compute_sync_health
from apiripple.registry.overview import _run_row, source_summary
from apiripple.registry.repo import NotFoundError, RegistryRepo
from apiripple.store.db import Store


def list_documents(
    store: Store,
    source_id: str,
    *,
    kind: str | None = None,
    q: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """Live documents of one source."""
    where = ["r.source_id = ?", "r.status != 'removed'"]
    params: list[Any] = [source_id]
    if kind:
        where.append("r.kind = ?")
        params.append(kind)
    if q:
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        where.append("(pg.display_name LIKE ? ESCAPE '\\' OR r.note_path LIKE ? ESCAPE '\\')")
        params += [f"%{escaped}%", f"%{escaped}%"]
    clause = " AND ".join(where)
    base = f"FROM page_registry r LEFT JOIN pages pg ON pg.page_key = r.page_key WHERE {clause}"
    with store.connect() as conn:
        total = conn.execute(f"SELECT COUNT(*) {base}", params).fetchone()[0]
        rows = conn.execute(
            "SELECT r.page_id, r.kind, r.note_path, pg.display_name, pg.portal_url, "
            f"pg.last_changed {base} ORDER BY COALESCE(pg.display_name, r.page_id) "
            "LIMIT ? OFFSET ?",
            [*params, max(1, min(limit, 200)), max(0, offset)],
        ).fetchall()
        kinds = [
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT kind FROM page_registry WHERE source_id = ? "
                "AND status != 'removed' AND kind IS NOT NULL ORDER BY kind",
                (source_id,),
            )
        ]
    return {"total": int(total), "kinds": kinds, "items": [dict(r) for r in rows]}


def list_all_runs(
    store: Store, limit: int = 50, source_id: str | None = None
) -> list[dict[str, Any]]:
    sql = (
        "SELECT r.id, r.source_id, r.trigger, r.adapter_version, r.started_at, r.finished_at, "
        "r.status, r.pages_total, r.pages_ok, r.pages_not_modified, r.pages_failed, "
        "r.summary_json, s.display_name AS source_name FROM runs r "
        "LEFT JOIN sources s ON s.id = r.source_id WHERE r.kind = 'sync'"
    )
    params: list[Any] = []
    if source_id:
        sql += " AND r.source_id = ?"
        params.append(source_id)
    sql += " ORDER BY r.id DESC LIMIT ?"
    params.append(max(1, min(limit, 200)))
    with store.connect() as conn:
        rows = conn.execute(sql, params).fetchall()
    out = []
    for row in rows:
        item = _run_row(row)
        item["source_name"] = row["source_name"]
        out.append(item)
    return out


def run_detail(store: Store, run_id: int) -> dict[str, Any]:
    """One run with the stage facts and the redacted config it started with."""
    with store.connect() as conn:
        row = conn.execute(
            "SELECT r.*, s.display_name AS source_name FROM runs r "
            "LEFT JOIN sources s ON s.id = r.source_id WHERE r.id = ?",
            (run_id,),
        ).fetchone()
    if row is None:
        raise NotFoundError(f"Run not found: {run_id}")
    item = _run_row(row)
    summary = json.loads(row["summary_json"] or "{}")
    item["source_name"] = row["source_name"]
    item["config"] = json.loads(row["config_json"]) if row["config_json"] else None
    item["missing"] = summary.get("missing") or {}
    item["publish"] = summary.get("publish") or {}
    item["cancelled"] = bool(summary.get("cancelled"))
    item["discovery_failures"] = list(summary.get("discovery_failures") or [])
    return item


def global_overview(store: Store, schedules: list[dict[str, Any]]) -> dict[str, Any]:
    repo = RegistryRepo(store)
    by_id = {s["source_id"]: s for s in schedules}
    domains = repo.list_domains()
    cards: list[dict[str, Any]] = []
    attention: list[dict[str, Any]] = []
    totals = {"sources": 0, "enabled": 0, "healthy": 0, "documents": 0, "changes_7d": 0}
    upcoming: list[str] = []
    for dom in domains:
        rows = [source_summary(store, s, by_id) for s in repo.list_sources(domain_id=dom["id"])]
        last = sorted((r["last_run_at"] for r in rows if r["last_run_at"]), reverse=True)
        cards.append(
            {
                "id": dom["id"],
                "display_name": dom["display_name"],
                "sources": len(rows),
                "enabled": sum(r["enabled"] for r in rows),
                "healthy": sum(r["health"] == "healthy" for r in rows),
                "documents": sum(r["documents"] for r in rows),
                "changes_7d": sum(r["changes_7d"] for r in rows),
                "last_run_at": last[0] if last else None,
            }
        )
        for r in rows:
            totals["sources"] += 1
            totals["enabled"] += int(r["enabled"])
            totals["healthy"] += int(r["health"] == "healthy")
            totals["documents"] += r["documents"]
            totals["changes_7d"] += r["changes_7d"]
            if r["next_run_time"]:
                upcoming.append(r["next_run_time"])
            if r["health"] in ("failing", "warning"):
                attention.append(
                    {
                        "source_id": r["id"],
                        "domain_id": dom["id"],
                        "display_name": r["display_name"],
                        "health": r["health"],
                        "last_run_at": r["last_run_at"],
                    }
                )
    activity = list_all_runs(store, limit=10)
    sync_health = compute_sync_health(store, active_job=store.active_job())
    return {
        "totals": {
            **totals,
            "domains": len(domains),
            "next_run_time": min(upcoming) if upcoming else None,
        },
        "domains": cards,
        "needs_attention": attention,
        "activity": activity,
        "first_run": totals["enabled"] == 0 and not activity,
        "sync_health": sync_health,
    }


def search_registry(
    store: Store, q: str, *, domain_id: str | None = None, limit: int = 8
) -> dict[str, Any]:
    """Command-palette search over sources and documents, optionally inside one domain."""
    term = q.strip()
    if not term:
        return {"sources": [], "documents": []}
    escaped = term.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
    like = f"%{escaped}%"
    cap = max(1, min(limit, 25))
    scope = " AND s.domain_id = ?" if domain_id else ""
    extra: list[Any] = [domain_id] if domain_id else []
    with store.connect() as conn:
        sources = conn.execute(
            "SELECT s.id, s.domain_id, s.display_name FROM sources s "
            "WHERE s.archived_at IS NULL AND (s.display_name LIKE ? ESCAPE '\\' "
            f"OR s.id LIKE ? ESCAPE '\\'){scope} ORDER BY s.display_name LIMIT ?",
            [like, like, *extra, cap],
        ).fetchall()
        documents = conn.execute(
            "SELECT r.page_id, r.source_id, s.domain_id, pg.display_name FROM page_registry r "
            "JOIN sources s ON s.id = r.source_id "
            "LEFT JOIN pages pg ON pg.page_key = r.page_key "
            "WHERE r.status != 'removed' AND pg.display_name LIKE ? ESCAPE '\\'"
            f"{scope} ORDER BY pg.display_name LIMIT ?",
            [like, *extra, cap],
        ).fetchall()
    return {"sources": [dict(r) for r in sources], "documents": [dict(r) for r in documents]}
