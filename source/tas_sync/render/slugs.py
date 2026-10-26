from __future__ import annotations

import html
import re


def moc_slug(api_title: str) -> str:
    """Stable MOC filename slug from the full API title (VAULT-7)."""
    text = html.unescape(api_title or "api").strip().lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return (text[:96] or "api")
