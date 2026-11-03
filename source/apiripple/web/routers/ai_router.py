"""v6 P6: optional BYOK Claude endpoints (read-only)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from apiripple.ai.client import AnthropicClient, AnthropicError, anthropic_api_key
from apiripple.ai.services import ask_vault_markdown, draft_brief_markdown, explain_change_markdown
from apiripple.config import get_settings
from apiripple.features import ai_enabled
from apiripple.intel import insight
from apiripple.store.db import Store

router = APIRouter(prefix="/api/ai", tags=["ai"])


def _store() -> Store:
    store = Store(get_settings().db_path())
    store.init_schema()
    return store


def _require_ai() -> None:
    if not ai_enabled():
        raise HTTPException(status_code=403, detail="AI features are disabled in settings")
    if not anthropic_api_key():
        raise HTTPException(
            status_code=503,
            detail="Set APIRIPPLE_ANTHROPIC_API_KEY in the environment to use AI endpoints",
        )


class DraftBriefBody(BaseModel):
    change_ids: list[int] = Field(min_length=1, max_length=insight.MAX_CHANGES)
    customer_id: str | None = Field(default=None, max_length=64)
    title: str = Field(default="Change brief", max_length=120)


class ExplainChangeBody(BaseModel):
    change_id: int = Field(ge=1)
    customer_id: str | None = Field(default=None, max_length=64)


class AskVaultBody(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    domain_id: str | None = Field(default=None, max_length=64)
    source_id: str | None = Field(default=None, max_length=64)
    limit: int = Field(default=8, ge=1, le=20)


@router.get("/status")
def api_ai_status() -> dict[str, Any]:
    return {
        "feature_ai": ai_enabled(),
        "key_set": bool(anthropic_api_key()),
        "available": ai_enabled() and bool(anthropic_api_key()),
    }


@router.post("/draft-brief")
def api_draft_brief(body: DraftBriefBody) -> dict[str, Any]:
    _require_ai()
    try:
        return draft_brief_markdown(
            _store(),
            change_ids=body.change_ids,
            customer_id=body.customer_id,
            title=body.title,
        )
    except insight.InsightError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AnthropicError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/explain-change")
def api_explain_change(body: ExplainChangeBody) -> dict[str, Any]:
    _require_ai()
    try:
        return explain_change_markdown(
            _store(),
            change_id=body.change_id,
            customer_id=body.customer_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except insight.InsightError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AnthropicError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/ask-vault")
def api_ask_vault(body: AskVaultBody) -> dict[str, Any]:
    _require_ai()
    try:
        return ask_vault_markdown(
            _store(),
            question=body.question,
            domain_id=body.domain_id,
            source_id=body.source_id,
            limit=body.limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AnthropicError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
