from __future__ import annotations

import base64
import hashlib
import hmac
import json
import uuid
from typing import Any

import httpx


def standard_webhooks_signature(secret: str, msg_id: str, timestamp: str, body: bytes) -> str:
    """Standard Webhooks v1 signature (base64 HMAC-SHA256)."""
    signed = f"{msg_id}.{timestamp}.{body.decode('utf-8')}"
    digest = hmac.new(secret.encode("utf-8"), signed.encode("utf-8"), hashlib.sha256).digest()
    return base64.b64encode(digest).decode("ascii")


def deliver_webhook(
    url: str,
    secret: str,
    event_type: str,
    payload: dict[str, Any],
    *,
    timeout_s: float = 10.0,
) -> dict[str, Any]:
    body = json.dumps({"type": event_type, "data": payload}, separators=(",", ":")).encode("utf-8")
    msg_id = str(uuid.uuid4())
    timestamp = str(int(__import__("time").time()))
    signature = standard_webhooks_signature(secret, msg_id, timestamp, body)
    headers = {
        "Content-Type": "application/json",
        "webhook-id": msg_id,
        "webhook-timestamp": timestamp,
        "webhook-signature": f"v1,{signature}",
    }
    with httpx.Client(timeout=timeout_s, follow_redirects=False) as client:
        response = client.post(url, content=body, headers=headers)
    return {
        "status_code": response.status_code,
        "ok": 200 <= response.status_code < 300,
        "webhook_id": msg_id,
    }


def deliver_teams(
    url: str, event_type: str, payload: dict[str, Any], *, timeout_s: float = 10.0
) -> dict[str, Any]:
    """Post an Adaptive Card to a Teams incoming webhook."""
    from apiripple.intel.teams import teams_card

    with httpx.Client(timeout=timeout_s, follow_redirects=False) as client:
        response = client.post(url, json=teams_card(event_type, payload))
    return {"status_code": response.status_code, "ok": 200 <= response.status_code < 300}
