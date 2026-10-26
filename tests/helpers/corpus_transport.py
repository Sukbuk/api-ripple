from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx

from tests.golden.harness import load_manifest


def build_corpus_transport(
    manifest: dict[str, Any] | None = None,
    *,
    etag: str | None = None,
    fail_cdn_suffixes: set[str] | None = None,
) -> httpx.MockTransport:
    manifest = manifest or load_manifest()
    etag = etag or manifest.get("etag", "W/\"test\"")
    fail_cdn_suffixes = fail_cdn_suffixes or set()
    html_map: dict[str, bytes] = {}
    tests_root = Path(__file__).resolve().parent.parent
    for suffix, rel in manifest["html_by_cdn_suffix"].items():
        path = (tests_root / rel).resolve()
        html_map[suffix] = path.read_bytes()

    toc_by_source: dict[str, dict] = {}
    for src in manifest["sources"]:
        toc_path = (tests_root / src["toc"]).resolve()
        toc_by_source[src["id"]] = json.loads(toc_path.read_text(encoding="utf-8"))

    async def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith(".json"):
            source_id = path.rsplit("/", 1)[-1].removesuffix(".json")
            toc = toc_by_source.get(source_id)
            if toc is None:
                return httpx.Response(404)
            return httpx.Response(200, content=json.dumps(toc).encode("utf-8"))

        for suffix, body in html_map.items():
            if suffix not in path:
                continue
            if suffix in fail_cdn_suffixes:
                return httpx.Response(500, text="upstream error")
            if request.headers.get("if-none-match") == etag:
                return httpx.Response(304, headers={"etag": etag})
            return httpx.Response(200, content=body, headers={"etag": etag})
        return httpx.Response(404, text=f"unmocked {request.url}")

    return httpx.MockTransport(handler)
