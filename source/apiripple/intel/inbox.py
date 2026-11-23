"""Review inbox: ordering, grouping, review state and mutes (33 section 6).

Review state is local and reversible. Nothing here deletes a change; a mute hides rows for a
stated scope until it expires.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from apiripple.intel import customers as cust
from apiripple.intel import watchlists as wl
from apiripple.intel.evidence import feed_evidence_sql, row_has_feed_evidence
from apiripple.intel.risk import DISMISS_REASONS, REVIEW_STATUSES, RISK_LABELS
from apiripple.intel.tiers import TIERS, tier_for_change
from apiripple.store.db import Store, utc_now_iso

LAST_INBOX_VISIT_KEY = "last_inbox_visit_at"

MUTE_SCOPES = ("page_key", "entity_ref", "rule")
MAX_MUTE_DAYS = 365
_OPEN = ("new", "saved")
_MAX_BATCH = 500


class InboxError(ValueError):
    pass


def _active_mute_sql() -> str:
    return (
        "NOT EXISTS (SELECT 1 FROM change_mutes m WHERE m.expires_at > ? AND ("
        "(m.scope_kind = 'page_key' AND m.scope_value = c.page_key) OR "
        "(m.scope_kind = 'entity_ref' AND m.scope_value = c.entity_ref AND "
        "c.entity_ref IS NOT NULL) OR "
        "(m.scope_kind = 'rule' AND m.scope_value = c.risk_basis AND c.risk_basis IS NOT NULL)))"
    )


def _item(row: Any) -> dict[str, Any]:
    item = dict(row)
    item["detail"] = json.loads(item.pop("detail_json") or "{}")
    item["risk_label"] = RISK_LABELS.get(item["technical_risk"], "Unclassified")
    # CI-INV-4: no earlier version means no evidence; the earlier text is never reconstructed.
    item["evidence_available"] = row_has_feed_evidence(item)
    return item


def list_inbox(
    store: Store,
    *,
    watchlist_id: int | None = None,
    customer_id: str | None = None,
    status: str = "open",
    risk: str | None = None,
    tier: str | None = None,
    source_id: str | None = None,
    run_id: int | None = None,
    include_muted: bool = False,
    include_baseline: bool = False,
    require_evidence: bool = True,
    rollup: bool = True,
    since_last_visit: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    """Changes in the default review order: watchlist unreviewed, risk, saved, newest."""
    if tier is not None and tier not in TIERS:
        raise InboxError(f"tier must be one of: {', '.join(TIERS)}")
    cap, off = max(1, min(limit, 200)), max(0, offset)
    clauses = ["1=1"]
    params: list[Any] = []
    last_visit_at = store.get_app_state(LAST_INBOX_VISIT_KEY)
    join_runs = since_last_visit and bool(last_visit_at)
    if since_last_visit and last_visit_at:
        clauses.append("r.started_at > ?")
        params.append(str(last_visit_at))
    if status == "open":
        clauses.append("c.review_status IN ('new', 'saved')")
    elif status in REVIEW_STATUSES:
        clauses.append("c.review_status = ?")
        params.append(status)
    elif status != "all":
        raise InboxError(f"status must be open, all or one of: {', '.join(REVIEW_STATUSES)}")
    if risk:
        clauses.append("c.technical_risk = ?")
        params.append(risk)
    if source_id:
        clauses.append("c.source_id = ?")
        params.append(source_id)
    if run_id is not None:
        clauses.append("c.run_id = ?")
        params.append(run_id)
    if not include_baseline:
        clauses.append("c.is_baseline = 0")
    if require_evidence:
        clauses.append(feed_evidence_sql())
    if not include_muted:
        clauses.append(_active_mute_sql())
        params.append(utc_now_iso())

    watchlist_rules: dict[str, list[str]] | None = None
    in_watchlist = "0"
    order_params: list[Any] = []
    if watchlist_id is not None:
        found = wl.get_watchlist(store, watchlist_id)
        if found is None:
            raise InboxError("Watchlist not found")
        watchlist_rules = found["rules"]
        wclause, wparams = wl.match_clause(found["rules"])
        clauses.append(f"({wclause})")
        params.extend(wparams)
        in_watchlist = "1"
    customer_manifest: dict[str, Any] | None = None
    if customer_id is not None:
        customer = cust.get_customer(store, customer_id)
        if customer is None:
            raise InboxError("Customer not found")
        customer_manifest = customer["manifest"]
        if customer["source_ids"]:
            marks = ",".join("?" for _ in customer["source_ids"])
            clauses.append(f"c.source_id IN ({marks})")
            params.extend(customer["source_ids"])
    where = " AND ".join(clauses)
    run_join = " JOIN runs r ON r.id = c.run_id" if join_runs else ""
    base = (
        f"FROM changes c LEFT JOIN pages p ON p.page_key = c.page_key"
        f" LEFT JOIN page_registry pr ON pr.page_key = c.page_key{run_join}"
    )
    fetch_cap = cap if tier is None else min(cap * 8, 1600)
    with store.connect() as conn:
        if tier is None:
            total = conn.execute(
                f"SELECT COUNT(*) AS n {base} WHERE {where}", params
            ).fetchone()["n"]
        rows = conn.execute(
            f"""
            SELECT c.id, c.run_id, c.page_key, c.change_type, c.detail_json, c.source_id,
                   c.operation, c.technical_risk, c.risk_basis, c.detector, c.entity_ref,
                   c.before_version_id, c.after_version_id, c.review_status, c.review_reason,
                   c.insight_note, p.display_name, p.portal_url, p.page_id,
                   pr.note_path AS note_path,
                   vb.version_no AS before_no, va.version_no AS after_no
            {base}
            LEFT JOIN page_versions vb ON vb.id = c.before_version_id
            LEFT JOIN page_versions va ON va.id = c.after_version_id
            WHERE {where}
            ORDER BY
                CASE WHEN c.review_status = 'new' AND {in_watchlist} = 1 THEN 0 ELSE 1 END,
                CASE c.technical_risk WHEN 'breaking' THEN 0
                    WHEN 'potential_breaking' THEN 1 ELSE 2 END,
                CASE c.review_status WHEN 'saved' THEN 0 ELSE 1 END,
                c.id DESC
            LIMIT ? OFFSET ?
            """,
            (*params, *order_params, fetch_cap, off if tier is None else 0),
        ).fetchall()
    items = [_item(r) for r in rows]
    for item in items:
        item["tier"] = tier_for_change(item, watchlist_rules, customer_manifest)
    if tier is not None:
        filtered = [i for i in items if i["tier"] == tier]
        total = len(filtered)
        items = filtered[off : off + cap]
    if rollup and not include_baseline:
        from apiripple.intel import rollup as roll

        items = roll.rollup_items(items)
    tier_counts = {name: 0 for name in TIERS}
    for item in items:
        tier_counts[str(item.get("tier") or "background")] += 1
    return {
        "items": items,
        "total": total,
        "limit": cap,
        "offset": off,
        "last_inbox_visit_at": last_visit_at,
        "since_last_visit": bool(since_last_visit and last_visit_at),
        "tier_counts": tier_counts,
    }


def group_inbox(
    store: Store, *, status: str = "open", limit: int = 50, offset: int = 0
) -> dict[str, Any]:
    """Collapse rows from the same run, source and kind of change; drill-down keeps every row."""
    cap, off = max(1, min(limit, 200)), max(0, offset)
    status_sql = "c.review_status IN ('new', 'saved')" if status == "open" else "1=1"
    with store.connect() as conn:
        rows = conn.execute(
            f"""
            SELECT c.run_id, c.source_id, c.change_type, c.technical_risk,
                   COUNT(*) AS count, MIN(c.id) AS first_id, MAX(c.id) AS last_id,
                   COUNT(DISTINCT c.page_key) AS pages
            FROM changes c WHERE {status_sql} AND c.is_baseline = 0
            AND {feed_evidence_sql()} AND {_active_mute_sql()}
            GROUP BY c.run_id, c.source_id, c.change_type, c.technical_risk
            ORDER BY CASE c.technical_risk WHEN 'breaking' THEN 0
                     WHEN 'potential_breaking' THEN 1 ELSE 2 END, MAX(c.id) DESC
            LIMIT ? OFFSET ?
            """,
            (utc_now_iso(), cap, off),
        ).fetchall()
    return {"groups": [dict(r) for r in rows], "limit": cap, "offset": off}


def set_review(
    store: Store, change_ids: list[int], status: str, reason: str | None = None
) -> dict[int, str]:
    """Set review state; returns the previous state per id so the caller can undo."""
    if status not in REVIEW_STATUSES:
        raise InboxError(f"status must be one of: {', '.join(REVIEW_STATUSES)}")
    if status == "dismissed" and reason not in DISMISS_REASONS:
        raise InboxError(f"A dismissal needs a reason: {', '.join(DISMISS_REASONS)}")
    if not change_ids or len(change_ids) > _MAX_BATCH:
        raise InboxError(f"Pass between 1 and {_MAX_BATCH} change ids")
    marks = ",".join("?" for _ in change_ids)
    stamp = utc_now_iso() if status in ("reviewed", "dismissed") else None
    with store.connect() as conn:
        previous = {
            int(r["id"]): r["review_status"]
            for r in conn.execute(
                f"SELECT id, review_status FROM changes WHERE id IN ({marks})", change_ids
            )
        }
        conn.execute(
            f"UPDATE changes SET review_status = ?, review_reason = ?, reviewed_at = ? "
            f"WHERE id IN ({marks})",
            (status, reason if status == "dismissed" else None, stamp, *change_ids),
        )
    return previous


def undo_review(store: Store, previous: dict[int, str]) -> None:
    for status in set(previous.values()):
        ids = [i for i, s in previous.items() if s == status]
        set_review(store, ids, status, "irrelevant" if status == "dismissed" else None)


def create_mute(
    store: Store, scope_kind: str, scope_value: str, days: int, reason: str = ""
) -> dict[str, Any]:
    if scope_kind not in MUTE_SCOPES:
        raise InboxError(f"scope_kind must be one of: {', '.join(MUTE_SCOPES)}")
    if not scope_value.strip() or len(scope_value) > 300:
        raise InboxError("A mute needs a scope value (at most 300 characters)")
    if not 1 <= days <= MAX_MUTE_DAYS:
        raise InboxError(f"A mute lasts between 1 and {MAX_MUTE_DAYS} days; none is permanent")
    now = datetime.now(UTC).replace(microsecond=0)
    expires = (now + timedelta(days=days)).isoformat()
    with store.connect() as conn:
        cur = conn.execute(
            "INSERT INTO change_mutes (scope_kind, scope_value, reason, expires_at, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (scope_kind, scope_value.strip(), reason.strip()[:300], expires, now.isoformat()),
        )
        mute_id = int(cur.lastrowid)
    return {
        "id": mute_id,
        "scope_kind": scope_kind,
        "scope_value": scope_value.strip(),
        "reason": reason.strip()[:300],
        "expires_at": expires,
    }


def list_mutes(store: Store, *, active_only: bool = True) -> list[dict[str, Any]]:
    sql = "SELECT * FROM change_mutes"
    params: list[Any] = []
    if active_only:
        sql += " WHERE expires_at > ?"
        params.append(utc_now_iso())
    with store.connect() as conn:
        return [dict(r) for r in conn.execute(sql + " ORDER BY id DESC", params)]


def delete_mute(store: Store, mute_id: int) -> bool:
    with store.connect() as conn:
        return conn.execute("DELETE FROM change_mutes WHERE id = ?", (mute_id,)).rowcount > 0
