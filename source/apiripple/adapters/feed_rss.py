from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import Any

import httpx

from apiripple.fetch.policy import validate_fetch_url
from apiripple.config import Settings


def fetch_rss_entries(url: str, settings: Settings, *, limit: int = 20) -> list[dict[str, Any]]:
    """Parse RSS/Atom-like feed into changelog_entry-shaped dicts (M6 feed adapter)."""
    validate_fetch_url(url, settings)
    # Every request, including each redirect hop, goes through the same SSRF check.
    hooks = {"request": [lambda request: validate_fetch_url(str(request.url), settings)]}
    with httpx.Client(timeout=30.0, follow_redirects=True, event_hooks=hooks) as client:
        response = client.get(url, headers={"User-Agent": settings.user_agent})
        response.raise_for_status()
        root = ET.fromstring(response.text)
    items: list[dict[str, Any]] = []
    for item in root.iter():
        if item.tag.endswith("item") or item.tag.endswith("entry"):
            title = _child_text(item, "title")
            link = _child_text(item, "link") or item.attrib.get("href", "")
            published = _child_text(item, "pubDate") or _child_text(item, "updated")
            summary = _child_text(item, "description") or _child_text(item, "summary")
            if title:
                items.append(
                    {
                        "source": "feed",
                        "title": title,
                        "url": link,
                        "published_at": published,
                        "summary": summary,
                        "payload": {"feed_url": url},
                    }
                )
            if len(items) >= limit:
                break
    return items


def _child_text(node: ET.Element, local: str) -> str:
    for child in node:
        if child.tag.endswith(local):
            return (child.text or "").strip()
    return ""
