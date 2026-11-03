"""v6 P0.4: roll up change rows by page and run for the Inbox feed."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

_RESTRUCTURE_MIN = 6


def _is_member_message(msg: str) -> bool:
    m = msg.lower()
    return "member" in m or "sdk" in m or m.startswith("+ ") or m.startswith("- ")


def rollup_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collapse rows that share a run and page; detect mass restructure on one page."""
    if not items:
        return items
    groups: dict[tuple[int, str], list[dict[str, Any]]] = defaultdict(list)
    for item in items:
        groups[(int(item["run_id"]), str(item["page_key"]))].append(item)

    out: list[dict[str, Any]] = []
    for (_run, _key), rows in groups.items():
        if len(rows) < _RESTRUCTURE_MIN:
            out.extend(rows)
            continue
        adds = sum(1 for r in rows if str(r.get("detail", {}).get("event")) == "added")
        removes = sum(1 for r in rows if str(r.get("detail", {}).get("event")) == "removed")
        memberish = sum(
            1 for r in rows if _is_member_message(str(r.get("detail", {}).get("message") or ""))
        )
        if adds + removes >= _RESTRUCTURE_MIN and memberish >= _RESTRUCTURE_MIN // 2:
            lead = rows[0]
            summary = {
                **lead,
                "rollup": True,
                "rollup_count": len(rows),
                "rollup_child_ids": [int(r["id"]) for r in rows],
                "detail": {
                    **(lead.get("detail") or {}),
                    "message": (
                        f"Restructured: {adds} added, {removes} removed on this page "
                        f"({len(rows)} items)"
                    ),
                },
                "technical_risk": "potential_breaking"
                if any(r.get("technical_risk") == "potential_breaking" for r in rows)
                else lead.get("technical_risk"),
            }
            out.append(summary)
        else:
            out.extend(rows)
    return out
