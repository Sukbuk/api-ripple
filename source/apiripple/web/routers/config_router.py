from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from apiripple.ai.providers.factory import VALID_PROVIDERS
from apiripple.cms.settings_validate import validate_cms_settings
from apiripple.config import clear_settings_cache, get_settings
from apiripple.config_persist import (
    PERSIST_FIELDS,
    SECRET_FIELDS,
    apply_secret_updates,
    save_settings_yaml,
    settings_for_api,
    settings_json_schema,
)
from apiripple.graph.neo4j_store import neo4j_health
from apiripple.path_safety import env_disables_path_checks, validate_path_updates
from apiripple.web.restart_only import RESTART_DEFERRED_FIELDS, RESTART_ONLY_FIELDS

router = APIRouter(prefix="/api/config", tags=["config"])


class ConfigUpdatePayload(BaseModel):
    max_concurrency: int | None = None
    requests_per_second: float | None = None
    max_retries: int | None = None
    success_threshold: float | None = None
    graph_rebuild_after_run: bool | None = None
    sdk_member_limit: int | None = Field(default=None, ge=1, le=10000)
    neo4j_uri: str | None = None
    neo4j_user: str | None = None
    neo4j_password: str | None = None
    neo4j_database: str | None = None
    neo4j_auto_sync: bool | None = None
    ui_bind_host: str | None = None
    feature_graph: bool | None = None
    feature_neo4j: bool | None = None
    feature_ai: bool | None = None
    feature_experimental: bool | None = None
    feature_coaching_decks: bool | None = None
    feature_discovery: bool | None = None
    feature_cms_push: bool | None = None
    hydration_repo_path: str | None = Field(default=None, max_length=1024)
    cms_repo_path: str | None = Field(default=None, max_length=1024)
    node_path: str | None = Field(default=None, max_length=1024)
    ai_provider: str | None = Field(default=None, max_length=32)
    ai_model: str | None = Field(default=None, max_length=120)
    claude_cli_path: str | None = Field(default=None, max_length=512)
    ai_disclosure_acknowledged: bool | None = None
    ai_cli_visible_on_failure: bool | None = None
    job_log_retention_days: int | None = Field(default=None, ge=1, le=365)
    config_dir: str | None = None
    data_dir: str | None = None
    vault_dir: str | None = None
    staging_dir: str | None = None
    user_agent: str | None = None


@router.get("")
def api_get_config() -> dict[str, Any]:
    settings = get_settings()
    from apiripple.config import load_sources

    sf = load_sources(settings)
    return {
        "settings": settings_for_api(settings),
        "sources": [{"id": s.id, "title": s.title, "enabled": s.enabled} for s in sf.sources],
    }


@router.get("/schema")
def api_config_schema() -> dict[str, Any]:
    return settings_json_schema()


@router.post("/neo4j/test")
def api_neo4j_test() -> dict[str, Any]:
    return neo4j_health()


@router.put("")
def api_put_config(payload: ConfigUpdatePayload) -> dict[str, Any]:
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return {"status": "ok", "restart_required": False, "restart_fields": []}
    settings = get_settings()
    secret_updates = {k: updates.pop(k) for k in list(updates) if k in SECRET_FIELDS}
    restart_raw = {k: updates.pop(k) for k in list(updates) if k in RESTART_DEFERRED_FIELDS}
    for key in list(updates):
        if key not in RESTART_ONLY_FIELDS:
            continue
        current = getattr(settings, key, None)
        proposed = updates[key]
        if proposed is None or str(proposed) == str(current):
            updates.pop(key)
            continue
        raise HTTPException(
            status_code=403,
            detail=f"{key} can only be changed in settings.yaml (restart required)",
        )
    for key in updates:
        if key not in PERSIST_FIELDS:
            raise HTTPException(status_code=400, detail=f"Field not persistable: {key}")
    restart_deferred: dict[str, Any] = {}
    for key, value in restart_raw.items():
        if value is None:
            continue
        current = getattr(settings, key, None)
        if current is not None and str(current) == str(value):
            continue
        restart_deferred[key] = value
    typed: dict[str, Any] = {}
    if "ai_provider" in updates:
        provider = updates.get("ai_provider")
        if provider is not None and str(provider).strip().lower() not in VALID_PROVIDERS:
            raise HTTPException(status_code=400, detail=f"Invalid ai_provider: {provider}")
    for key, value in updates.items():
        if value is None:
            continue
        if key.endswith("_dir") and isinstance(value, str):
            typed[key] = value
        else:
            typed[key] = value
    path_updates = {
        k: str(v)
        for k, v in {**typed, **restart_deferred}.items()
        if k.endswith("_dir")
    }
    if path_updates and not env_disables_path_checks():
        try:
            validate_path_updates(path_updates)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    # CMS-push paths point at foreign repos, so they use their own validator, not path_safety.
    try:
        validate_cms_settings(typed)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if secret_updates:
        try:
            apply_secret_updates(secret_updates)
        except ValueError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
    yaml_updates = {**typed, **restart_deferred}
    if yaml_updates:
        save_settings_yaml(yaml_updates)
    if typed or secret_updates:
        clear_settings_cache()
    restart_fields = list(restart_deferred.keys())
    return {
        "status": "ok",
        "restart_required": bool(restart_fields),
        "restart_fields": restart_fields,
    }
