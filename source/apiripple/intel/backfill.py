"""Fill risk columns on rows written before migration 008 (idempotent)."""

from __future__ import annotations

import json

from apiripple.intel.risk import classify, fingerprint
from apiripple.store.db import Store


def backfill_changes(store: Store, *, batch: int = 2000) -> int:
    """Classify legacy rows. Returns how many rows were updated.

    A row is legacy while ``fingerprint`` is NULL. Version ids stay NULL: the earlier text is
    never reconstructed (CI-INV-4), so the UI shows "Evidence unavailable" for these rows.
    """
    updated = 0
    with store.connect() as conn:
        while True:
            rows = conn.execute(
                "SELECT id, run_id, page_key, change_type, detail_json FROM changes "
                "WHERE fingerprint IS NULL ORDER BY id LIMIT ?",
                (batch,),
            ).fetchall()
            if not rows:
                break
            seen: dict[str, int] = {}
            for row in rows:
                detail = json.loads(row["detail_json"] or "{}")
                cls = classify(row["change_type"], detail)
                base = fingerprint(row["page_key"], row["change_type"], detail)
                seq = seen.get(f"{row['run_id']}:{base}", 0)
                seen[f"{row['run_id']}:{base}"] = seq + 1
                conn.execute(
                    "UPDATE changes SET technical_risk = ?, risk_basis = ?, detector = ?, "
                    "operation = COALESCE(operation, ?), fingerprint = ? WHERE id = ?",
                    (
                        cls.technical_risk,
                        cls.risk_basis,
                        cls.detector,
                        cls.operation,
                        f"legacy:{row['id']}:{base}",
                        row["id"],
                    ),
                )
                updated += 1
    return updated
