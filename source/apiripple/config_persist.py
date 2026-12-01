from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml

from apiripple import envvars
from apiripple.brand import ENV_PREFIX, LEGACY_ENV_PREFIX
from apiripple.config import Settings, _dotenv_path, get_settings
from apiripple.web.restart_only import RESTART_DEFERRED_FIELDS, RESTART_ONLY_FIELDS

SECRET_FIELDS = frozenset({"github_token", "neo4j_password"})
SECRET_ENV_KEYS: dict[str, str] = {
    "github_token": "APIRIPPLE_GITHUB_TOKEN",
    "neo4j_password": "APIRIPPLE_NEO4J_PASSWORD",
}
PERSIST_FIELDS = frozenset(
    {
        "max_concurrency",
        "requests_per_second",
        "max_retries",
        "success_threshold",
        "graph_rebuild_after_run",
        "sdk_member_limit",
        "neo4j_uri",
        "neo4j_user",
        "neo4j_database",
        "neo4j_auto_sync",
        "ui_bind_host",
        "feature_graph",
        "feature_neo4j",
        "feature_ai",
        "feature_experimental",
        "feature_coaching_decks",
        "feature_discovery",
        "feature_cms_push",
        "hydration_repo_path",
        "cms_repo_path",
        "node_path",
        "ai_provider",
        "ai_model",
        "claude_cli_path",
        "ai_disclosure_acknowledged",
        "ai_cli_visible_on_failure",
        "job_log_retention_days",
        "config_dir",
        "data_dir",
        "vault_dir",
        "staging_dir",
        "user_agent",
    }
)

FIELD_GROUPS: dict[str, str] = {
    "max_concurrency": "Fetch",
    "requests_per_second": "Fetch",
    "max_retries": "Fetch",
    "user_agent": "Fetch",
    "success_threshold": "Pipeline",
    "graph_rebuild_after_run": "Graph",
    "sdk_member_limit": "Graph",
    "neo4j_uri": "Neo4j",
    "neo4j_user": "Neo4j",
    "neo4j_database": "Neo4j",
    "neo4j_auto_sync": "Neo4j",
    "ai_provider": "AI",
    "ai_model": "AI",
    "claude_cli_path": "AI",
    "ai_disclosure_acknowledged": "AI",
    "ai_cli_visible_on_failure": "AI",
    "config_dir": "Paths",
    "data_dir": "Paths",
    "vault_dir": "Paths",
    "staging_dir": "Paths",
    "hydration_repo_path": "CMS push",
    "cms_repo_path": "CMS push",
    "node_path": "CMS push",
    "feature_cms_push": "CMS push",
    "ui_bind_host": "Server",
    "github_token": "Secrets",
    "neo4j_password": "Secrets",
}


def settings_yaml_path(settings: Settings | None = None) -> Path:
    settings = settings or get_settings()
    return settings.resolved_config_dir() / "settings.yaml"


def load_yaml_dict(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {}
    return data


def save_settings_yaml(updates: dict[str, Any], settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    path = settings_yaml_path(settings)
    if settings.config_dir:
        path = settings.resolved_config_dir() / "settings.yaml"
    current = load_yaml_dict(path)
    for key, value in updates.items():
        if key in SECRET_FIELDS:
            continue
        if key not in PERSIST_FIELDS:
            continue
        if value is None:
            current.pop(key, None)
        else:
            current[key] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(current, sort_keys=False), encoding="utf-8")


def env_file_path() -> Path:
    return _dotenv_path()


def _quote_env_value(value: str) -> str:
    if re.search(r'[\s#"\']', value):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return value


def set_env_file_value(env_key: str, value: str | None) -> None:
    """Set or remove one key in the repo-root `.env` file (secrets only)."""
    if not re.fullmatch(r"(?:APIRIPPLE|TAS)_[A-Z0-9_]+", env_key):
        raise ValueError(f"Invalid env key: {env_key}")
    path = env_file_path()
    lines: list[str] = []
    if path.is_file():
        lines = path.read_text(encoding="utf-8").splitlines()
    out: list[str] = []
    found = False
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            out.append(line)
            continue
        key_part = line.split("=", 1)[0].strip()
        if key_part == env_key:
            found = True
            if value:
                out.append(f"{env_key}={_quote_env_value(value)}")
            continue
        out.append(line)
    if value and not found:
        out.append(f"{env_key}={_quote_env_value(value)}")
    text = "\n".join(out)
    if text:
        text += "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def apply_secret_updates(updates: dict[str, Any]) -> None:
    for field, value in updates.items():
        if field not in SECRET_FIELDS:
            continue
        if _env_locked(field):
            raise ValueError(f"{field} is locked by environment variable")
        env_key = SECRET_ENV_KEYS[field]
        if value is None:
            continue
        # Drop any deprecated TAS_* twin so it can't shadow or resurrect the value.
        legacy_key = LEGACY_ENV_PREFIX + env_key[len(ENV_PREFIX) :]
        set_env_file_value(legacy_key, None)
        os.environ.pop(legacy_key, None)
        text = str(value)
        if text == "":
            set_env_file_value(env_key, None)
            os.environ.pop(env_key, None)
        else:
            set_env_file_value(env_key, text)
            os.environ[env_key] = text


def settings_for_api(settings: Settings) -> dict[str, Any]:
    data = settings.model_dump(mode="json")
    out: dict[str, Any] = {}
    for key, value in data.items():
        if key in SECRET_FIELDS:
            out[key] = None
            out[f"{key}_set"] = bool(getattr(settings, key, None))
            out[f"{key}_locked"] = _env_locked(key)
        else:
            out[key] = value
    return out


def settings_json_schema() -> dict[str, Any]:
    schema = Settings.model_json_schema()
    props = schema.get("properties", {})
    for name, prop in props.items():
        prop.setdefault("x-apiripple-group", FIELD_GROUPS.get(name, "General"))
        if name in SECRET_FIELDS:
            prop["x-apiripple-secret"] = True
        locked = _env_locked(name)
        if locked:
            prop["x-apiripple-locked-by-env"] = True
        if name in RESTART_ONLY_FIELDS | RESTART_DEFERRED_FIELDS:
            prop["x-apiripple-restart-required"] = True
            prop["x-apiripple-writable-via-api"] = name in RESTART_DEFERRED_FIELDS
    return schema


def _env_locked(field_name: str) -> bool:
    return envvars.is_set(field_name.upper())
