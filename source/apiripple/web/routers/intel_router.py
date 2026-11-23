"""Review inbox, watchlists, mutes, insight notes and briefs (A6, docs/plan/v4/33)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field

from apiripple.config import get_settings
from apiripple.features import experimental_enabled
from apiripple.intel import deadlines, inbox, insight
from apiripple.intel import evidence as ev
from apiripple.intel import watchlists as wl
from apiripple.store.db import Store
from apiripple.vault.fs_ops import VaultFsError

router = APIRouter(prefix="/api", tags=["inbox"])


def _store() -> Store:
    store = Store(get_settings().db_path())
    store.init_schema()
    return store


def _require_experimental() -> None:
    if not experimental_enabled():
        raise HTTPException(
            status_code=403, detail="Experimental features are disabled in settings"
        )


def _bad(exc: Exception) -> HTTPException:
    return HTTPException(status_code=422, detail=str(exc))


class ReviewBody(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=500)
    status: str
    reason: str | None = None


class UndoBody(BaseModel):
    previous: dict[int, str]


class MuteBody(BaseModel):
    scope_kind: str
    scope_value: str = Field(min_length=1, max_length=300)
    days: int = Field(ge=1, le=inbox.MAX_MUTE_DAYS)
    reason: str = Field(default="", max_length=300)


class WatchlistBody(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    rules: dict[str, Any] = Field(default_factory=dict)
    notes: str = Field(default="", max_length=2000)


class WatchlistPatch(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    rules: dict[str, Any] | None = None
    notes: str | None = Field(default=None, max_length=2000)


class InsightBody(BaseModel):
    change_ids: list[int] = Field(min_length=1, max_length=insight.MAX_CHANGES)
    title: str = Field(min_length=1, max_length=120)
    author: str = Field(default="", max_length=120)


class InsightRefreshBody(BaseModel):
    path: str = Field(min_length=1, max_length=500)


class BriefBody(BaseModel):
    change_ids: list[int] = Field(min_length=1, max_length=insight.MAX_CHANGES)
    insight_paths: list[str] = Field(default_factory=list, max_length=20)
    title: str = Field(default="Change brief", max_length=120)


class CustomerBriefBody(BaseModel):
    customer_id: str = Field(min_length=1, max_length=64)
    since: str | None = Field(default=None, max_length=40)
    title: str = Field(default="Customer brief", max_length=120)


@router.get("/inbox")
def api_inbox(
    watchlist_id: int | None = None,
    customer_id: str | None = None,
    status: str = "open",
    risk: str | None = None,
    tier: str | None = None,
    source_id: str | None = None,
    run_id: int | None = None,
    include_muted: bool = False,
    include_baseline: bool = False,
    rollup: bool = True,
    since_last_visit: bool = False,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    try:
        return inbox.list_inbox(
            _store(),
            watchlist_id=watchlist_id,
            customer_id=customer_id,
            status=status,
            risk=risk or None,
            tier=tier or None,
            source_id=source_id or None,
            run_id=run_id,
            include_muted=include_muted,
            include_baseline=include_baseline,
            rollup=rollup,
            since_last_visit=since_last_visit,
            limit=limit,
            offset=offset,
        )
    except inbox.InboxError as exc:
        raise _bad(exc) from exc


@router.get("/inbox/groups")
def api_inbox_groups(
    status: str = "open", limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)
) -> dict[str, Any]:
    return inbox.group_inbox(_store(), status=status, limit=limit, offset=offset)


@router.get("/inbox/{change_id}/evidence")
def api_inbox_evidence(change_id: int) -> dict[str, Any]:
    payload = ev.build_evidence(_store(), change_id)
    if payload is None:
        raise HTTPException(status_code=404, detail="Change not found")
    return payload


@router.post("/inbox/review")
def api_review(body: ReviewBody) -> dict[str, Any]:
    try:
        previous = inbox.set_review(_store(), body.ids, body.status, body.reason)
    except inbox.InboxError as exc:
        raise _bad(exc) from exc
    return {"updated": len(previous), "previous": previous}


@router.post("/inbox/undo")
def api_undo(body: UndoBody) -> dict[str, Any]:
    try:
        inbox.undo_review(_store(), body.previous)
    except inbox.InboxError as exc:
        raise _bad(exc) from exc
    return {"restored": len(body.previous)}


@router.get("/inbox/mutes")
def api_mutes(active_only: bool = True) -> dict[str, Any]:
    return {"items": inbox.list_mutes(_store(), active_only=active_only)}


@router.post("/inbox/mutes", status_code=201)
def api_create_mute(body: MuteBody) -> dict[str, Any]:
    try:
        return inbox.create_mute(
            _store(), body.scope_kind, body.scope_value, body.days, body.reason
        )
    except inbox.InboxError as exc:
        raise _bad(exc) from exc


@router.delete("/inbox/mutes/{mute_id}", status_code=204)
def api_delete_mute(mute_id: int) -> None:
    if not inbox.delete_mute(_store(), mute_id):
        raise HTTPException(status_code=404, detail="Mute not found")


@router.get("/watchlists")
def api_watchlists() -> dict[str, Any]:
    return {"items": wl.list_watchlists(_store())}


@router.post("/watchlists", status_code=201)
def api_create_watchlist(body: WatchlistBody) -> dict[str, Any]:
    try:
        return wl.create_watchlist(_store(), body.name, body.rules, body.notes)
    except wl.WatchlistError as exc:
        raise _bad(exc) from exc


@router.patch("/watchlists/{watchlist_id}")
def api_update_watchlist(watchlist_id: int, body: WatchlistPatch) -> dict[str, Any]:
    try:
        found = wl.update_watchlist(
            _store(), watchlist_id, name=body.name, rules=body.rules, notes=body.notes
        )
    except wl.WatchlistError as exc:
        raise _bad(exc) from exc
    if found is None:
        raise HTTPException(status_code=404, detail="Watchlist not found")
    return found


@router.delete("/watchlists/{watchlist_id}", status_code=204)
def api_delete_watchlist(watchlist_id: int) -> None:
    if not wl.delete_watchlist(_store(), watchlist_id):
        raise HTTPException(status_code=404, detail="Watchlist not found")


@router.post("/watchlists/{watchlist_id}/seen", status_code=204)
def api_watchlist_seen(watchlist_id: int) -> None:
    store = _store()
    if wl.get_watchlist(store, watchlist_id) is None:
        raise HTTPException(status_code=404, detail="Watchlist not found")
    wl.mark_seen(store, watchlist_id)


@router.post("/insights", status_code=201)
def api_create_insight(body: InsightBody) -> dict[str, Any]:
    try:
        return insight.create_insight(
            _store(),
            get_settings().resolved_vault_dir(),
            change_ids=body.change_ids,
            title=body.title,
            author=body.author,
        )
    except (insight.InsightError, VaultFsError, ValueError) as exc:
        raise _bad(exc) from exc


@router.post("/insights/refresh")
def api_refresh_insight(body: InsightRefreshBody) -> dict[str, Any]:
    try:
        changed = insight.refresh_insight(_store(), get_settings().resolved_vault_dir(), body.path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Insight not found") from exc
    except (insight.InsightError, ValueError) as exc:
        raise _bad(exc) from exc
    return {"path": body.path, "changed": changed}


@router.get("/deadlines")
def api_deadlines(
    since: str | None = None, limit: int = Query(100, ge=1, le=500)
) -> dict[str, Any]:
    _require_experimental()
    return {"items": deadlines.list_deadlines(_store(), since_iso=since, limit=limit)}


@router.get("/deadlines.ics")
def api_deadlines_ics(
    since: str | None = None, limit: int = Query(100, ge=1, le=500)
) -> Response:
    _require_experimental()
    items = deadlines.list_deadlines(_store(), since_iso=since, limit=limit)
    return Response(content=deadlines.render_ics(items), media_type="text/calendar; charset=utf-8")


@router.post("/briefs/customer")
def api_customer_brief(body: CustomerBriefBody) -> Response:
    _require_experimental()
    try:
        text = insight.prepare_customer_brief(
            _store(), body.customer_id, body.since, title=body.title
        )
    except insight.InsightError as exc:
        raise _bad(exc) from exc
    return Response(content=text, media_type="text/markdown; charset=utf-8")


@router.post("/briefs")
def api_brief(body: BriefBody) -> Response:
    _require_experimental()
    try:
        text = insight.prepare_brief(
            _store(),
            change_ids=body.change_ids,
            insight_paths=body.insight_paths,
            vault=get_settings().resolved_vault_dir(),
            title=body.title,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Insight not found") from exc
    except (insight.InsightError, ValueError) as exc:
        raise _bad(exc) from exc
    return Response(content=text, media_type="text/markdown; charset=utf-8")
