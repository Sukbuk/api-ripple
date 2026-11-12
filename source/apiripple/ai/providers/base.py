"""LLM provider protocol (v6 P6)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class LLMResult:
    text: str
    usage: dict[str, Any] = field(default_factory=dict)
    provider: str = ""
    model: str = ""
    cached: bool = False


class LLMProvider(Protocol):
    provider_id: str

    def complete(
        self,
        *,
        system: str,
        user: str,
        max_tokens: int,
        task_id: str = "",
    ) -> LLMResult: ...
