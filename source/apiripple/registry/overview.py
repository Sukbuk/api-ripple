"""Read models for the domain and source screens (UX4-3, UX4-4).

Everything here is a query over SQLite; nothing fetches or writes. Health is a word, never just a
colour: ``healthy``, ``warning``, ``failing``, ``never_run`` or ``disabled``.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from apiripple.registry.policy import effective_policy
from apiripple.registry.repo import RegistryRepo
from apiripple.registry.spec import load_source_spec
from apiripple.registry.state import SourceStateRepo
from apiripple.store.db import Store

_WINDOW_DAYS = 7


def _health(enabled: bool, last_run: dict[str, Any] | None) -> str:
    if not enabled:
        return "disabled"
    if last_run is None:
        return "never_run"
    if last_run["status"] in ("failed", "interrupted"):
        return "failing"
    if last_run["status"] == "partial" or (last_run["pages_failed"] or 0) > 0:
        return "warning"
    return "healthy"


def _run_row(row: Any) -> dict[str, Any]:
    item = dict(row)
    summary = json.loads(item.pop("summary_json") or "{}")
    item["published"] = bool(summary.get("published"))
    item["gate"] = summary.get("gate") or ""
    item["errors"] = list(summary.get("errors") or [])[:10]
    item["notices"] = list(summary.get("notices") or [])[:20]
    return item


def list_runs(store: Store, source_id: str, limit: int = 30) -> list[dict[str, Any]]:
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT id, source_id, trigger, adapter_version, started_at, finished_at, status, "
            "pages_total, pages_ok, pages_not_modified, pages_failed, summary_json "
            "FROM runs WHERE source_id = ? ORDER BY id DESC LIMIT ?",
            (source_id, max(1, min(limit, 100))),
        ).fetchall()
    return [_run_row(r) for r in rows]


def _counts(store: Store, source_id: str) -> dict[str, int]:
    cutoff = (datetime.now(UTC) - timedelta(days=_WINDOW_DAYS)).isoformat()
    with store.connect() as conn:
        documents = conn.execute(
            "SELECT COUNT(*) FROM page_registry WHERE source_id = ? AND status != 'removed'",
            (source_id,),
        ).fetchone()[0]
        changes = conn.execute(
            "SELECT COUNT(*) FROM changes c "
            "JOIN page_registry p ON p.page_key = c.page_key "
            "JOIN runs r ON r.id = c.run_id "
            "WHERE p.source_id = ? AND r.started_at >= ? AND c.is_baseline = 0",
            (source_id, cutoff),
        ).fetchone()[0]
    return {"documents": int(documents), "changes_7d": int(changes)}


def recent_changes(store: Store, source_id: str, limit: int = 5) -> list[dict[str, Any]]:
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT c.id, c.run_id, c.change_type, c.detail_json, pg.display_name, "
            "r.started_at AS at FROM changes c "
            "JOIN page_registry p ON p.page_key = c.page_key "
            "LEFT JOIN pages pg ON pg.page_key = c.page_key "
            "JOIN runs r ON r.id = c.run_id WHERE p.source_id = ? AND c.is_baseline = 0 "
            "ORDER BY c.id DESC LIMIT ?",
            (source_id, limit),
        ).fetchall()
    out: list[dict[str, Any]] = []
    for row in rows:
        detail = json.loads(row["detail_json"] or "{}")
        out.append(
            {
                "id": row["id"],
                "run_id": row["run_id"],
                "change_type": row["change_type"],
                "message": str(detail.get("message") or detail.get("summary") or ""),
                "display_name": row["display_name"],
                "at": row["at"],
            }
        )
    return out


def source_summary(
    store: Store, source: dict[str, Any], schedules: dict[str, Any]
) -> dict[str, Any]:
    """One row of the domain's source table."""
    runs = list_runs(store, source["id"], limit=1)
    last = runs[0] if runs else None
    state = SourceStateRepo(store).get(source["id"])
    counts = _counts(store, source["id"])
    sched = schedules.get(source["id"]) or {}
    return {
        "id": source["id"],
        "display_name": source["display_name"],
        "adapter": source["adapter"],
        "enabled": source["enabled"],
        "archived": bool(source["archived_at"]),
        "targets": len(RegistryRepo(store).list_targets(source["id"])),
        "schedule": sched.get("schedule"),
        "schedule_origin": sched.get("origin", "none"),
        "next_run_time": sched.get("next_run_time"),
        "health": _health(source["enabled"], last),
        "last_run_status": last["status"] if last else None,
        "last_run_at": last["started_at"] if last else None,
        "last_success_at": state["last_success_at"],
        "documents": counts["documents"],
        "changes_7d": counts["changes_7d"],
    }


def domain_overview(
    store: Store, domain_id: str, schedules: list[dict[str, Any]]
) -> dict[str, Any]:
    repo = RegistryRepo(store)
    domain = repo.require_domain(domain_id)
    by_id = {s["source_id"]: s for s in schedules}
    rows = [source_summary(store, src, by_id) for src in repo.list_sources(domain_id=domain_id)]
    healthy = sum(r["health"] == "healthy" for r in rows)
    attention = [r["id"] for r in rows if r["health"] in ("failing", "warning")]
    upcoming = sorted(r["next_run_time"] for r in rows if r["next_run_time"])
    return {
        "domain": domain,
        "sources": rows,
        "kpis": {
            "sources": len(rows),
            "enabled": sum(r["enabled"] for r in rows),
            "healthy": healthy,
            "documents": sum(r["documents"] for r in rows),
            "changes_7d": sum(r["changes_7d"] for r in rows),
            "next_run_time": upcoming[0] if upcoming else None,
        },
        "needs_attention": attention,
    }


def source_overview(
    store: Store, source_id: str, schedules: list[dict[str, Any]], settings: Any
) -> dict[str, Any]:
    repo = RegistryRepo(store)
    source = repo.require_source(source_id)
    by_id = {s["source_id"]: s for s in schedules}
    summary = source_summary(store, source, by_id)
    spec = load_source_spec(repo, source_id)
    policy = effective_policy(spec, settings)
    return {
        "source": source,
        "domain_name": repo.require_domain(source["domain_id"])["display_name"],
        "summary": summary,
        "targets": repo.list_targets(source_id),
        "recent_changes": recent_changes(store, source_id),
        "runs": list_runs(store, source_id, limit=5),
        "policy": [
            {"key": k, "value": v.value, "origin": v.origin, "clamped": v.clamped}
            for k, v in policy.items()
        ],
    }
