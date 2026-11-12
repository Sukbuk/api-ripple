"""Versioned system prompts with optional workspace overrides."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

_PKG = Path(__file__).resolve().parent


@dataclass(frozen=True)
class TaskPromptMeta:
    task_id: str
    version: str
    max_output_tokens: int
    extras: dict[str, Any]


def _workspace_prompt_dir() -> Path | None:
    from apiripple.config import get_settings

    cfg = get_settings().resolved_config_dir() / "ai" / "prompts"
    return cfg if cfg.is_dir() else cfg.parent if (cfg.parent / "manifest.yaml").is_file() else None


def workspace_prompt_dir() -> Path:
    from apiripple.config import get_settings

    return get_settings().resolved_config_dir() / "ai" / "prompts"


@lru_cache(maxsize=1)
def _load_manifest() -> dict[str, Any]:
    path = _PKG / "manifest.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def list_tasks() -> dict[str, TaskPromptMeta]:
    tasks = _load_manifest().get("tasks") or {}
    out: dict[str, TaskPromptMeta] = {}
    for task_id, raw in tasks.items():
        if not isinstance(raw, dict):
            continue
        extras = {k: v for k, v in raw.items() if k not in {"version", "max_output_tokens"}}
        out[task_id] = TaskPromptMeta(
            task_id=task_id,
            version=str(raw.get("version") or "1"),
            max_output_tokens=int(raw.get("max_output_tokens") or 2048),
            extras=extras,
        )
    return out


def system_prompt(task_id: str) -> str:
    pkg_file = _PKG / f"{task_id}.system.md"
    override = workspace_prompt_dir() / f"{task_id}.system.md"
    if override.is_file():
        return override.read_text(encoding="utf-8").strip()
    if not pkg_file.is_file():
        raise KeyError(f"Unknown AI task: {task_id}")
    return pkg_file.read_text(encoding="utf-8").strip()


def template_fingerprint(task_id: str) -> str:
    meta = list_tasks().get(task_id)
    version = meta.version if meta else "0"
    body = system_prompt(task_id)
    digest = hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]
    return f"{task_id}@{version}:{digest}"


def max_output_tokens(task_id: str) -> int:
    meta = list_tasks().get(task_id)
    return meta.max_output_tokens if meta else 2048


def task_extra(task_id: str, key: str, default: Any = None) -> Any:
    meta = list_tasks().get(task_id)
    if not meta:
        return default
    return meta.extras.get(key, default)
