"""Anthropic Messages API via httpx. Key comes from env only."""

from __future__ import annotations

import os
from typing import Any

import httpx

ANTHROPIC_MESSAGES_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-sonnet-4-20250514"  # override via APIRIPPLE_ANTHROPIC_MODEL
DEFAULT_MAX_TOKENS = 4096


def anthropic_api_key() -> str | None:
    raw = os.environ.get("APIRIPPLE_ANTHROPIC_API_KEY", "").strip()
    return raw or None


class AnthropicError(RuntimeError):
    pass


def default_model() -> str:
    raw = os.environ.get("APIRIPPLE_ANTHROPIC_MODEL", "").strip()
    return raw or DEFAULT_MODEL


class AnthropicClient:
    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        timeout_s: float = 120.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        key = (api_key or anthropic_api_key() or "").strip()
        if not key:
            raise AnthropicError("APIRIPPLE_ANTHROPIC_API_KEY is not set")
        self._api_key = key
        self.model = model if model is not None else default_model()
        self._timeout = timeout_s
        self._transport = transport

    def complete(
        self,
        *,
        system: str,
        user: str,
        max_tokens: int = DEFAULT_MAX_TOKENS,
    ) -> tuple[str, dict[str, Any]]:
        """Return assistant text and usage metadata from the API."""
        payload = {
            "model": self.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        headers = {
            "x-api-key": self._api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        with httpx.Client(timeout=self._timeout, transport=self._transport) as client:
            response = client.post(ANTHROPIC_MESSAGES_URL, json=payload, headers=headers)
        if response.status_code >= 400:
            detail = response.text[:500]
            raise AnthropicError(f"Anthropic API error {response.status_code}: {detail}")
        data = response.json()
        blocks = data.get("content") or []
        text_parts = [b.get("text", "") for b in blocks if b.get("type") == "text"]
        text = "".join(text_parts).strip()
        usage = data.get("usage") or {}
        meta = {
            "model": data.get("model") or self.model,
            "input_tokens": usage.get("input_tokens"),
            "output_tokens": usage.get("output_tokens"),
        }
        return text, meta
