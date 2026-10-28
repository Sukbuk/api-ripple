from __future__ import annotations

import json
import uuid
from typing import Any

import httpx

from apiripple.notify.webhook import deliver_webhook
from apiripple.store.db import Store, utc_now_iso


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
        channel = rule["channel"]
        config = json.loads(rule.get("config_json") or "{}")
        status = "skipped"
        detail: dict[str, Any] = {}
        try:
            if channel == "inapp":
                status = "delivered"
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


def maybe_notify_breaking_change(
    store: Store,
    *,
    page_key: str,
    run_id: int,
    detail: dict[str, Any],
) -> None:
    if detail.get("severity") != "breaking":
        return
    emit_notification_event(
        store,
        "changes.breaking",
        {
            "page_key": page_key,
            "run_id": run_id,
            "message": detail.get("message"),
            "path": detail.get("path"),
        },
        dedupe_key=f"breaking:{run_id}:{page_key}:{detail.get('path')}",
    )
