"""Backward-compatible Anthropic client imports."""

from __future__ import annotations

from apiripple.ai.providers.anthropic_api import (
    DEFAULT_MODEL,
    AnthropicApiProvider,
    AnthropicError,
    anthropic_api_key,
    default_model,
)

AnthropicClient = AnthropicApiProvider
DEFAULT_MAX_TOKENS = 4096

__all__ = [
    "AnthropicClient",
    "AnthropicError",
    "DEFAULT_MAX_TOKENS",
    "DEFAULT_MODEL",
    "anthropic_api_key",
    "default_model",
]
