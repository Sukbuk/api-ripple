"""Record a confirmed removal as a change row (A5 carry-over).

The pipeline confirms a removal only after two healthy, complete discoveries in a row both lack
the document (``pipeline/missing.py``). Only then is a row written, so a flaky fetch never creates
a "removed" change. The row carries the earlier version as evidence; there is no later version.
"""

from __future__ import annotations

from typing import Any

from apiripple.intel.risk import classify
from apiripple.notify.hub import maybe_notify_breaking_change
from apiripple.store.db import Store


def _detail(adapter: str, kind: str | None, title: str) -> tuple[str, dict[str, Any]]:
    base = {"event": "removed", "origin": "upstream", "path": "", "before": title, "after": None}
    if adapter == "openapi":
        return "contract", {
            **base,
            "message": f"Operation removed: {title}",
            "severity": "breaking",
            "rule": "openapi:operation-removed",
            "detector": "openapi-native@1",
        }
    if adapter == "aps_toc":
        severity = "breaking" if kind == "endpoint" else "docs"
        return "removed", {
            **base,
            "message": f"Page removed: {title}",
            "severity": severity,
        }
    return "text", {
        **base,
        "message": f"Removed: {title}",
        "severity": "docs",
        "detector": "text@1",
    }


def record_removals(
    store: Store, *, run_id: int, source_id: str, adapter: str, page_ids: set[str]
) -> int:
    """Write one change per confirmed-removed document. Returns how many rows were new."""
    if not page_ids:
        return 0
    marks = ",".join("?" for _ in page_ids)
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT r.page_id, r.page_key, r.kind, pg.display_name "
            "FROM page_registry r LEFT JOIN pages pg ON pg.page_key = r.page_key "
            f"WHERE r.source_id = ? AND r.page_id IN ({marks}) ORDER BY r.page_id",
            (source_id, *sorted(page_ids)),
        ).fetchall()
    added = 0
    for row in rows:
        title = row["display_name"] or row["page_id"]
        change_type, detail = _detail(adapter, row["kind"], title)
        stored = store.record_change(
            run_id, row["page_key"], change_type, detail, source_id=source_id
        )
        if stored is None:
            continue
        added += 1
        cls = classify(change_type, detail)
        maybe_notify_breaking_change(
            store,
            page_key=row["page_key"],
            run_id=run_id,
            detail=detail,
            change_id=stored,
            technical_risk=cls.technical_risk,
            risk_basis=cls.risk_basis,
        )
    return added
