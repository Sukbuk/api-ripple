"""v6 P0.1: decide whether a change row is baseline (recorded but not in the feed)."""

from __future__ import annotations

from typing import Any


def is_baseline_detail(detail: dict[str, Any], technical_risk: str) -> bool:
    """True when the row must not appear in Inbox, counts, digests or notifications."""
    if detail.get("origin") in ("tool", "parser_upgrade"):
        return True
    msg = str(detail.get("message") or "")
    if msg == "New page discovered":
        return True
    return False
