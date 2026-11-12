"""Response cache and audit metadata (no prompt text in audit)."""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from apiripple.ai.providers.base import LLMResult
from apiripple.config import get_settings

logger = logging.getLogger(__name__)


def _cache_dir() -> Path:
    root = get_settings().resolved_data_dir() / "ai_cache"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _audit_path() -> Path:
    root = get_settings().resolved_data_dir() / "logs"
    root.mkdir(parents=True, exist_ok=True)
    return root / "ai_audit.jsonl"


def cache_key(
    *,
    provider: str,
    model: str,
    template_fp: str,
    normalized_input: str,
) -> str:
    digest = hashlib.sha256(normalized_input.encode("utf-8")).hexdigest()
    raw = f"{provider}|{model}|{template_fp}|{digest}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def get_cached(key: str) -> LLMResult | None:
    path = _cache_dir() / f"{key}.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("text"), str):
        return None
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    return LLMResult(
        text=data["text"],
        usage=usage,
        provider=str(data.get("provider") or ""),
        model=str(data.get("model") or ""),
        cached=True,
    )


def set_cached(key: str, result: LLMResult) -> None:
    path = _cache_dir() / f"{key}.json"
    payload = {
        "text": result.text,
        "usage": result.usage,
        "provider": result.provider,
        "model": result.model,
    }
    path.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")


def append_audit(
    *,
    task_id: str,
    provider: str,
    model: str,
    usage: dict[str, Any],
    cache_hit: bool,
) -> None:
    row = {
        "at": datetime.now(timezone.utc).isoformat(),
        "task_id": task_id,
        "provider": provider,
        "model": model,
        "cache_hit": cache_hit,
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
    }
    try:
        with _audit_path().open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
    except OSError:
        logger.warning("Could not write AI audit row", exc_info=True)
