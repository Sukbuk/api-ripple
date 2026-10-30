"""Effective run policy: ``source.policy ?? domain.defaults ?? global``, each value with its origin.

The safety ceilings live here, in process code, and cannot be raised from the UI or the registry
(docs/plan/v4/32 section 6).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from apiripple.config import Settings
from apiripple.registry.spec import SourceSpec

CEILINGS: dict[str, float] = {
    "max_concurrency": 32,
    "requests_per_second": 20.0,
    "max_documents": 100_000,
}

_CASTS: dict[str, type] = {
    "success_threshold": float,
    "max_concurrency": int,
    "requests_per_second": float,
    "max_retries": int,
    "max_documents": int,
}

_LOWER: dict[str, float] = {
    "success_threshold": 0.0,
    "max_concurrency": 1,
    "requests_per_second": 0.1,
    "max_retries": 0,
    "max_documents": 1,
}


@dataclass(frozen=True)
class EffectiveValue:
    value: float | int
    origin: str  # "source" | "domain" | "global"
    clamped: bool = False


def _valid(key: str, raw: Any) -> float | int | None:
    if isinstance(raw, bool) or raw is None:
        return None
    try:
        value = _CASTS[key](raw)
    except (TypeError, ValueError):
        return None
    if value < _LOWER[key]:
        return None
    if key == "success_threshold" and value > 1.0:
        return None
    return value


def effective_policy(spec: SourceSpec, settings: Settings) -> dict[str, EffectiveValue]:
    global_values: dict[str, Any] = {
        "success_threshold": settings.success_threshold,
        "max_concurrency": settings.max_concurrency,
        "requests_per_second": settings.requests_per_second,
        "max_retries": settings.max_retries,
        "max_documents": int(CEILINGS["max_documents"]),
    }
    out: dict[str, EffectiveValue] = {}
    for key in _CASTS:
        value: float | int | None = None
        origin = "global"
        for layer, source in (("source", spec.policy), ("domain", spec.domain_defaults)):
            candidate = _valid(key, source.get(key))
            if candidate is not None:
                value, origin = candidate, layer
                break
        if value is None:
            value = _CASTS[key](global_values[key])
        clamped = False
        ceiling = CEILINGS.get(key)
        if ceiling is not None and value > ceiling:
            value, clamped = _CASTS[key](ceiling), True
        out[key] = EffectiveValue(value, origin, clamped)
    return out
