from __future__ import annotations

import json
from typing import Any

import httpx


def aps_mock_transport(
    *,
    toc_by_source: dict[str, dict[str, Any]],
    page_html: bytes,
    page_cdn_suffix: str,
    etag: str = '"fixture-etag-1"',
) -> httpx.MockTransport:
    """Mock CDN: TOC JSON + one HTML page with conditional GET (304 after first 200)."""

    async def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith(".json"):
            source_id = path.rsplit("/", 1)[-1].removesuffix(".json")
            toc = toc_by_source.get(source_id)
            if toc is None:
                return httpx.Response(404, text="unknown toc")
            return httpx.Response(200, content=json.dumps(toc).encode("utf-8"))

        if page_cdn_suffix in path or page_cdn_suffix in str(request.url):
            if request.headers.get("if-none-match") == etag:
                return httpx.Response(
                    304,
                    headers={"etag": etag, "last-modified": "Wed, 01 Jan 2025 00:00:00 GMT"},
                )
            return httpx.Response(
                200,
                content=page_html,
                headers={"etag": etag, "last-modified": "Wed, 01 Jan 2025 00:00:00 GMT"},
            )
        return httpx.Response(404, text=f"unmocked {request.url}")

    return httpx.MockTransport(handler)
