from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, HttpUrl

from apiripple.config import get_settings
from apiripple.notify.hub import emit_notification_event
from apiripple.notify.webhook import deliver_webhook
from apiripple.store.db import Store

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


def _store() -> Store:
    settings = get_settings()
    store = Store(settings.db_path())
    store.init_schema()
    return store


class RuleCreate(BaseModel):
    event_type: str = Field(min_length=1, max_length=120)
    channel: str = Field(pattern="^(inapp|webhook|teams)$")
    config: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True
    watchlist_id: int | None = None


class WatchlistCreate(BaseModel):
    kind: str = Field(pattern="^(page_key|source_id|scope)$")
    value: str = Field(min_length=1, max_length=500)
    label: str | None = None


class TestWebhookBody(BaseModel):
    url: HttpUrl
    secret: str = Field(min_length=8, max_length=256)


@router.get("/events")
def list_events(limit: int = 50) -> dict[str, Any]:
    store = _store()
    return {"events": store.list_notify_events(limit=limit)}


@router.get("/rules")
def list_rules() -> dict[str, Any]:
    store = _store()
    rules = store.list_notification_rules(enabled_only=False)
    for rule in rules:
        rule["config"] = json.loads(rule.pop("config_json") or "{}")
    return {"rules": rules}


@router.post("/rules", status_code=201)
def create_rule(body: RuleCreate) -> dict[str, Any]:
    store = _store()
    rule_id = store.create_notification_rule(
        body.event_type,
        body.channel,
        body.config,
        enabled=body.enabled,
        watchlist_id=body.watchlist_id,
    )
    return {"id": rule_id}


@router.get("/watchlist")
def list_watchlist() -> dict[str, Any]:
    return {"items": _store().list_watchlist()}


@router.post("/watchlist", status_code=201)
def add_watchlist(body: WatchlistCreate) -> dict[str, Any]:
    store = _store()
    item_id = store.add_watchlist_item(body.kind, body.value, body.label)
    return {"id": item_id}


@router.delete("/watchlist/{item_id}", status_code=204)
def delete_watchlist(item_id: int) -> None:
    _store().remove_watchlist_item(item_id)


@router.post("/test-webhook")
def test_webhook(body: TestWebhookBody) -> dict[str, Any]:
    result = deliver_webhook(
        str(body.url),
        body.secret,
        "test.ping",
        {"message": "APIRipple webhook test"},
    )
    if not result.get("ok"):
        raise HTTPException(status_code=502, detail=result)
    return result


@router.post("/test-event")
def test_event(event_type: str = "test.ping") -> dict[str, Any]:
    store = _store()
    event_id = emit_notification_event(store, event_type, {"message": "test"})
    return {"event_id": event_id}


@router.get("/feed.json")
def feed_json(limit: int = 50) -> dict[str, Any]:
    events = _store().list_notify_events(limit=limit)
    return {
        "version": "https://jsonfeed.org/version/1.1",
        "title": "APIRipple notifications",
        "items": [
            {
                "id": e["id"],
                "title": e["event_type"],
                "date_published": e["created_at"],
                "content_text": json.dumps(e.get("payload") or {}),
            }
            for e in events
        ],
    }
