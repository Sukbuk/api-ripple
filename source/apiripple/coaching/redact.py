"""Deck-specific secret redaction for slide body, notes, and examples."""

from __future__ import annotations

import re

from apiripple.pipeline.source_run import redact as _redact_struct

_BEARER = re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.I)
_CLIENT_SECRET = re.compile(
    r'((?:client_)?secret["\']?\s*[:=]\s*["\']?)[^"\'\s&]+', re.I
)
_TOKEN_JSON = re.compile(r'("(?:access_token|refresh_token)"\s*:\s*")[^"]+', re.I)


def redact_deck_text(text: str) -> str:
    if not text or not text.strip():
        return text
    out = _BEARER.sub(r"\1***", text)
    out = _CLIENT_SECRET.sub(r"\1***", out)
    out = _TOKEN_JSON.sub(r'\1***', out)
    return out


def redact_deck_value(value: object) -> object:
    cleaned = _redact_struct(value)
    if isinstance(cleaned, str):
        return redact_deck_text(cleaned)
    return cleaned