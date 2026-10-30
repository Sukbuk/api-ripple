from __future__ import annotations

import json
import uuid
from typing import Any

import httpx

from apiripple.notify.webhook import deliver_teams, deliver_webhook
from apiripple.store.db import Store


def emit_notification_event(
    store: Store,
    event_type: str,
    payload: dict[str, Any],
    *,
    dedupe_key: str | None = None,
) -> str:
    """Persist event, match rules, deliver channels. Returns event id."""
    if dedupe_key:
        existing = store.find_notify_event_by_dedupe(dedupe_key, event_type)
        if existing:
            return existing

    event_id = str(uuid.uuid4())
    body = dict(payload)
    if dedupe_key:
        body["_dedupe"] = dedupe_key
    store.insert_notify_event(event_id, event_type, body)
    rules = store.list_notification_rules(enabled_only=True, event_type=event_type)
    for rule in rules:
        if rule.get("watchlist_id") and not _in_watchlist(store, int(rule["watchlist_id"]), body):
            continue
        channel = rule["channel"]
        config = json.loads(rule.get("config_json") or "{}")
        status = "skipped"
        detail: dict[str, Any] = {}
        try:
            if channel == "inapp":
                status = "delivered"
            elif channel == "teams":
                url = str(config.get("url") or "").strip()
                if not url:
                    status = "failed"
                    detail = {"error": "missing url"}
                else:
                    detail = deliver_teams(url, event_type, body)
                    status = "delivered" if detail.get("ok") else "failed"
            elif channel == "webhook":
                url = str(config.get("url") or "").strip()
                secret = str(config.get("secret") or "").strip()
                if not url or not secret:
                    status = "failed"
                    detail = {"error": "missing url or secret"}
                else:
                    detail = deliver_webhook(url, secret, event_type, body)
                    status = "delivered" if detail.get("ok") else "failed"
            else:
                status = "failed"
                detail = {"error": f"unknown channel {channel}"}
        except (OSError, ValueError, TypeError, httpx.HTTPError) as exc:
            status = "failed"
            detail = {"error": type(exc).__name__, "message": str(exc)[:200]}
        store.insert_notification_delivery(
            event_id=event_id,
            rule_id=int(rule["id"]),
            channel=channel,
            status=status,
            detail=detail,
        )
    return event_id


def _in_watchlist(store: Store, watchlist_id: int, body: dict[str, Any]) -> bool:
    """A rule linked to a watchlist fires only for changes that watchlist matches."""
    from apiripple.intel import watchlists as wl

    found = wl.get_watchlist(store, watchlist_id)
    change_id = body.get("change_id")
    if found is None or not change_id:
        return False
    return int(change_id) in wl.matching_change_ids(store, found["rules"], [int(change_id)])


def maybe_notify_breaking_change(
    store: Store,
    *,
    page_key: str,
    run_id: int,
    detail: dict[str, Any],
    change_id: int | None = None,
    technical_risk: str | None = None,
    risk_basis: str | None = None,
    evidence_url: str | None = None,
) -> None:
    if detail.get("severity") not in ("breaking", "potential_breaking"):
        return
    emit_notification_event(
        store,
        "changes.breaking",
        {
            "page_key": page_key,
            "run_id": run_id,
            "message": detail.get("message"),
            "path": detail.get("path"),
            "change_id": change_id,
            "technical_risk": technical_risk,
            "risk_basis": risk_basis,
            "evidence_url": evidence_url,
        },
        dedupe_key=f"breaking:{run_id}:{page_key}:{detail.get('path')}",
    )
