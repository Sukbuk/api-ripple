"""Resolve the configured LLM provider."""

from __future__ import annotations

import os

from apiripple.ai.providers.anthropic_api import AnthropicApiProvider, anthropic_api_key
from apiripple.ai.providers.base import LLMProvider
from apiripple.ai.providers.claude_cli import ClaudeCliProvider, probe_claude_cli
from apiripple.config import Settings, get_settings

VALID_PROVIDERS = frozenset({"off", "claude_cli", "anthropic_api"})


def effective_ai_provider(settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    env = os.environ.get("APIRIPPLE_AI_PROVIDER", "").strip().lower()
    if env and env in VALID_PROVIDERS:
        return env
    raw = (getattr(settings, "ai_provider", None) or "").strip().lower()
    return raw if raw in VALID_PROVIDERS else "off"


def provider_ready(provider: str, settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    if provider == "anthropic_api":
        return bool(anthropic_api_key())
    if provider == "claude_cli":
        return bool(probe_claude_cli(settings.claude_cli_path).get("available"))
    return False


def resolve_provider_id(settings: Settings | None = None) -> str | None:
    """Return the provider to use when AI is enabled, or None if not configured."""
    settings = settings or get_settings()
    chosen = effective_ai_provider(settings)
    if chosen != "off" and provider_ready(chosen, settings):
        return chosen
    if chosen == "off":
        if provider_ready("claude_cli", settings):
            return "claude_cli"
        if provider_ready("anthropic_api", settings):
            return "anthropic_api"
    return None


def get_provider(settings: Settings | None = None) -> LLMProvider:
    settings = settings or get_settings()
    provider = resolve_provider_id(settings)
    if provider is None:
        raise RuntimeError("No AI provider is configured")
    model = (getattr(settings, "ai_model", None) or "").strip() or None
    if provider == "claude_cli":
        return ClaudeCliProvider(cli_path=settings.claude_cli_path or None, model=model)
    return AnthropicApiProvider(model=model)


def ai_status_payload(settings: Settings | None = None) -> dict[str, object]:
    from apiripple.features import ai_enabled

    settings = settings or get_settings()
    cli = probe_claude_cli(settings.claude_cli_path)
    key_set = bool(anthropic_api_key())
    configured = effective_ai_provider(settings)
    resolved = resolve_provider_id(settings)
    feature = ai_enabled(settings)
    return {
        "feature_ai": feature,
        "provider": configured,
        "provider_resolved": resolved,
        "cli_available": bool(cli.get("available")),
        "cli_version": cli.get("version"),
        "cli_path": cli.get("path"),
        "key_set": key_set,
        "disclosure_acknowledged": bool(getattr(settings, "ai_disclosure_acknowledged", False)),
        "available": feature and resolved is not None,
        "prompt_templates": _prompt_versions(),
    }


def _prompt_versions() -> dict[str, str]:
    from apiripple.ai.prompts import list_tasks

    return {task_id: meta.version for task_id, meta in list_tasks().items()}
