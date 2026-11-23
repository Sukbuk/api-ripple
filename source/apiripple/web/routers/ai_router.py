"""v6 P6: optional Claude AI endpoints (read-only)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from apiripple.ai.prompts import list_tasks, workspace_prompt_dir
from apiripple.ai.providers.anthropic_api import AnthropicError
from apiripple.ai.providers.claude_cli import ClaudeCliError
from apiripple.ai.providers.factory import ai_status_payload, resolve_provider_id
from apiripple.ai.services import ask_vault_markdown, draft_brief_markdown, explain_change_markdown
from apiripple.config import clear_settings_cache, get_settings
from apiripple.config_persist import save_settings_yaml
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
    settings = get_settings()
    if not settings.ai_disclosure_acknowledged:
        raise HTTPException(
            status_code=403,
            detail="Acknowledge the AI data disclosure in settings before using AI endpoints",
        )
    if resolve_provider_id(settings) is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "Configure an AI provider: install Claude Code and set ai_provider to claude_cli, "
                "or set APIRIPPLE_ANTHROPIC_API_KEY and ai_provider to anthropic_api"
            ),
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


class DisclosureBody(BaseModel):
    acknowledged: bool = True


@router.get("/status")
def api_ai_status() -> dict[str, Any]:
    return ai_status_payload()


@router.get("/prompts")
def api_ai_prompts() -> dict[str, Any]:
    tasks = list_tasks()
    return {
        "tasks": {
            task_id: {
                "version": meta.version,
                "max_output_tokens": meta.max_output_tokens,
                "extras": meta.extras,
            }
            for task_id, meta in tasks.items()
        },
        "workspace_override_dir": str(workspace_prompt_dir()),
    }


@router.post("/ack-disclosure")
def api_ai_ack_disclosure(body: DisclosureBody) -> dict[str, str]:
    if not body.acknowledged:
        raise HTTPException(status_code=400, detail="acknowledged must be true")
    save_settings_yaml({"ai_disclosure_acknowledged": True})
    clear_settings_cache()
    return {"status": "ok"}


@router.get("/agents-setup")
def api_ai_agents_setup() -> dict[str, str]:
    """Copy-paste snippets for Claude Code + MCP."""
    settings = get_settings()
    host = settings.ui_bind_host or "127.0.0.1"
    return {
        "mcp_stdio": "apiripple mcp",
        "mcp_add": (
            "claude mcp add --transport stdio apiripple -- apiripple mcp"
        ),
        "mcp_http": f"POST http://{host}:<port>/mcp",
        "llms_example": "apiripple llms --domain <id> --out ./_Exports",
        "docs": "docs/guide/agents.md",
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
    except (AnthropicError, ClaudeCliError, RuntimeError) as exc:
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
    except (AnthropicError, ClaudeCliError, RuntimeError) as exc:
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
    except (AnthropicError, ClaudeCliError, RuntimeError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
