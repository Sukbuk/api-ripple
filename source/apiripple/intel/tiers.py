"""v6 PR3: triage tiers for inbox rows and digests."""

from __future__ import annotations

import json
from typing import Any

from apiripple.intel.deadlines import message_has_deadline
from apiripple.intel.risk import RISK_LABELS

TIERS = ("needs_review", "worth_a_look", "background")
_MANIFEST_KEYS = (
    "sources",
    "page_ids",
    "page_keys",
    "entity_refs",
    "path_prefixes",
    "scopes",
    "methods",
)


def _detail(row: dict[str, Any]) -> dict[str, Any]:
    raw = row.get("detail")
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {}
    return {}


def _norm_manifest(manifest: dict[str, Any] | None) -> dict[str, list[str]]:
    raw = manifest or {}
    out: dict[str, list[str]] = {}
    for key in _MANIFEST_KEYS:
        values = raw.get(key) or []
        if not isinstance(values, list):
            continue
        out[key] = sorted({str(v).strip() for v in values if str(v).strip()})
    return out


def row_matches_rules(row: dict[str, Any], rules: dict[str, list[str]] | None) -> bool:
    """Python mirror of ``watchlists.match_clause`` for one inbox row."""
    if not rules:
        return False
    detail = _detail(row)
    entity_ref = str(row.get("entity_ref") or "")
    display = str(row.get("display_name") or "")
    detail_json = json.dumps(detail, sort_keys=True)

    selectors: list[bool] = []
    if rules.get("sources"):
        selectors.append(str(row.get("source_id") or "") in rules["sources"])
    if rules.get("page_keys"):
        selectors.append(str(row.get("page_key") or "") in rules["page_keys"])
    if rules.get("domains") or rules.get("tags"):
        return False

    filters_ok = True
    if rules.get("path_prefixes"):
        filters_ok = filters_ok and any(
            entity_ref.startswith(p) or p in display for p in rules["path_prefixes"]
        )
    if rules.get("methods"):
        filters_ok = filters_ok and any(display.startswith(f"{m} ") for m in rules["methods"])
    if rules.get("scopes"):
        filters_ok = filters_ok and any(s in detail_json for s in rules["scopes"])
    if rules.get("risks"):
        filters_ok = filters_ok and str(row.get("technical_risk") or "") in rules["risks"]
    if rules.get("ops"):
        filters_ok = filters_ok and str(row.get("operation") or "") in rules["ops"]

    if selectors:
        return any(selectors) and filters_ok
    if any(rules.get(k) for k in ("path_prefixes", "methods", "scopes", "risks", "ops")):
        return filters_ok
    return False


def row_matches_manifest(row: dict[str, Any], manifest: dict[str, Any] | None) -> bool:
    m = _norm_manifest(manifest)
    if not any(m.values()):
        return False
    detail = _detail(row)
    detail_json = json.dumps(detail, sort_keys=True)
    entity_ref = str(row.get("entity_ref") or "")
    display = str(row.get("display_name") or "")
    page_key = str(row.get("page_key") or "")
    page_id = str(row.get("page_id") or "")

    if m["sources"] and str(row.get("source_id") or "") in m["sources"]:
        return True
    if m["page_ids"] and page_id in m["page_ids"]:
        return True
    if m["page_keys"] and page_key in m["page_keys"]:
        return True
    if m["entity_refs"] and entity_ref in m["entity_refs"]:
        return True
    if m["path_prefixes"] and any(
        entity_ref.startswith(p) or p in display for p in m["path_prefixes"]
    ):
        return True
    if m["methods"] and any(display.startswith(f"{method} ") for method in m["methods"]):
        return True
    if m["scopes"] and any(scope in detail_json for scope in m["scopes"]):
        return True
    return False


def in_scope(
    row: dict[str, Any],
    rules: dict[str, list[str]] | None,
    manifest: dict[str, Any] | None,
) -> bool:
    return row_matches_rules(row, rules) or row_matches_manifest(row, manifest)


def tier_for_change(
    row: dict[str, Any],
    watchlist_rules: dict[str, list[str]] | None,
    customer_manifest: dict[str, Any] | None,
) -> str:
    """Map one change row to a triage tier."""
    risk = str(row.get("technical_risk") or "unknown")
    detail = _detail(row)
    msg = str(detail.get("message") or "")
    if message_has_deadline(msg):
        return "needs_review"
    if risk in ("breaking", "potential_breaking"):
        return "needs_review"
    scoped = in_scope(row, watchlist_rules, customer_manifest)
    if scoped:
        if risk == "non_breaking":
            return "worth_a_look"
        return "needs_review"
    return "background"


def humanize_change_line(row: dict[str, Any]) -> str:
    """Short line for digests and briefs; avoids raw engine strings."""
    detail = _detail(row)
    msg = str(detail.get("message") or row.get("change_type") or "Change")
    label = RISK_LABELS.get(str(row.get("technical_risk") or "unknown"), "Change")
    title = str(row.get("display_name") or row.get("page_key") or "Page")
    noisy = msg.startswith(("!", "+ ", "- ")) or "#root" in msg or "prose section" in msg.lower()
    if noisy or msg.lower().startswith("new page discovered"):
        return f"{label}: {title}"
    return f"{label}: {msg}"
