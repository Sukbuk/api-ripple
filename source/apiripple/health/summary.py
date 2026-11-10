"""v6 P0.6: one honest health story for Overview KPIs and the hero badge."""

from __future__ import annotations

from typing import Any

from apiripple.health.sync_health import compute_sync_health
from apiripple.registry.overview_more import global_overview
from apiripple.store.db import Store


def compute_overview_health(
    store: Store,
    schedules: list[dict[str, Any]],
    *,
    active_job: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Combine registry source health with sync run health.

    Precedence:
    1. Active sync job → running
    2. Any enabled source failing/warning → needs attention (degraded)
    3. Else sync_health from recent runs
    4. Registry healthy count is informational only (sources KPI)
    """
    sync = compute_sync_health(store, active_job=active_job)
    overview = global_overview(store, schedules)
    totals = overview.get("totals") or {}
    enabled = int(totals.get("enabled") or 0)
    healthy_sources = int(totals.get("healthy") or 0)
    attention = overview.get("needs_attention") or []

    if sync.get("state") == "running":
        hero = sync
    elif attention:
        hero = {
            "state": "degraded",
            "label": "Sources need attention",
            "success_ratio": sync.get("success_ratio"),
            "last_success_at": sync.get("last_success_at"),
            "last_run_status": sync.get("last_run_status"),
        }
    else:
        hero = sync

    return {
        "hero": hero,
        "sync_health": sync,
        "sources_enabled": enabled,
        "sources_healthy": healthy_sources,
        "sources_kpi_label": f"{healthy_sources} of {enabled} sources healthy"
        if enabled
        else "No sources enabled",
    }
