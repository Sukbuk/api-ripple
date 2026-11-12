"""Cached completion helper."""

from __future__ import annotations

from apiripple.ai.cache import append_audit, cache_key, get_cached, set_cached
from apiripple.ai.prompts import max_output_tokens, system_prompt, template_fingerprint
from apiripple.ai.providers.base import LLMProvider, LLMResult
from apiripple.ai.providers.factory import get_provider


def complete_task(
    task_id: str,
    user: str,
    *,
    provider: LLMProvider | None = None,
    max_tokens: int | None = None,
) -> LLMResult:
    provider = provider or get_provider()
    system = system_prompt(task_id)
    limit = max_tokens if max_tokens is not None else max_output_tokens(task_id)
    fp = template_fingerprint(task_id)
    normalized = user.strip()
    key = cache_key(
        provider=provider.provider_id,
        model=getattr(provider, "model", "") or "",
        template_fp=fp,
        normalized_input=normalized,
    )
    cached = get_cached(key)
    if cached is not None:
        append_audit(
            task_id=task_id,
            provider=cached.provider,
            model=cached.model,
            usage=cached.usage,
            cache_hit=True,
        )
        return cached
    result = provider.complete(system=system, user=normalized, max_tokens=limit, task_id=task_id)
    set_cached(key, result)
    append_audit(
        task_id=task_id,
        provider=result.provider,
        model=result.model,
        usage=result.usage,
        cache_hit=False,
    )
    return result
