"""v6 PR4: tiered run digest context (shared by vault notes and JSON reports)."""

from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

from apiripple.intel.tiers import TIERS, humanize_change_line, tier_for_change
from apiripple.store.db import Store


def _change_rows(store: Store, run_id: int) -> list[dict[str, Any]]:
    with store.connect() as conn:
        rows = conn.execute(
            """
            SELECT c.id, c.run_id, c.page_key, c.change_type, c.detail_json, c.source_id,
                   c.operation, c.technical_risk, c.risk_basis, c.detector, c.entity_ref,
                   p.display_name, p.portal_url, p.page_id,
                   m.note_path
            FROM changes c
            LEFT JOIN pages p ON p.page_key = c.page_key
            LEFT JOIN (
                SELECT page_id, MIN(note_path) AS note_path
                FROM vault_manifest WHERE owner = 'tool' GROUP BY page_id
            ) m ON m.page_id = p.page_id
            WHERE c.run_id = ? AND c.is_baseline = 0
            ORDER BY c.id
            """,
            (run_id,),
        ).fetchall()
    out: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["detail"] = json.loads(item.pop("detail_json") or "{}")
        out.append(item)
    return out


def build_tiered_digest(
    store: Store,
    run_id: int,
    *,
    watchlist_rules: dict[str, list[str]] | None = None,
    customer_manifest: dict[str, Any] | None = None,
) -> dict[str, Any]:
    rows = _change_rows(store, run_id)
    buckets: dict[str, list[dict[str, Any]]] = {tier: [] for tier in TIERS}
    for row in rows:
        tier = tier_for_change(row, watchlist_rules, customer_manifest)
        line = humanize_change_line(row)
        buckets[tier].append(
            {
                "change_id": int(row["id"]),
                "page_key": row["page_key"],
                "display_name": row.get("display_name") or row["page_key"],
                "portal_url": row.get("portal_url") or "",
                "note_path": row.get("note_path") or "",
                "source_id": row.get("source_id") or "",
                "technical_risk": row.get("technical_risk") or "unknown",
                "line": line,
                "is_new": str(row.get("detail", {}).get("message") or "").lower()
                == "new page discovered",
            }
        )
    counts = {tier: len(buckets[tier]) for tier in TIERS}
    return {
        "run_id": run_id,
        "counts": counts,
        "tiers": buckets,
        "total": sum(counts.values()),
    }
