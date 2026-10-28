from __future__ import annotations

from typing import Any

from apiripple.store.db import Store


def compute_sync_health(store: Store, *, active_job: dict[str, Any] | None) -> dict[str, Any]:
    """Honest sync health for Overview and /api/system/health (UX-2, M1)."""
    if active_job and active_job.get("status") in ("running", "queued"):
        return {
            "state": "running",
            "label": "Sync in progress",
            "success_ratio": None,
            "last_success_at": None,
            "last_run_status": active_job.get("status"),
        }

    runs = store.list_runs(20)
    if not runs:
        return {
            "state": "never_synced",
            "label": "Not synced yet",
            "success_ratio": None,
            "last_success_at": None,
            "last_run_status": None,
        }

    last = runs[0]
    successes = [r for r in runs if r.get("status") == "success"]
    last_success = successes[0] if successes else None

    ratio: float | None = None
    if last_success and int(last_success.get("pages_total") or 0) > 0:
        ratio = float(last_success.get("pages_ok") or 0) / float(last_success["pages_total"])

    if last.get("status") in ("failed", "partial", "interrupted"):
        state = "degraded"
        label = "Needs attention"
    elif last_success:
        if ratio is not None and ratio < 0.5:
            state = "degraded"
            label = "Low success ratio"
        else:
            state = "healthy"
            label = "Healthy"
    else:
        state = "degraded"
        label = "No successful run yet"

    return {
        "state": state,
        "label": label,
        "success_ratio": ratio,
        "last_success_at": last_success.get("finished_at") if last_success else None,
        "last_run_status": last.get("status"),
        "last_run_id": last.get("id"),
    }
