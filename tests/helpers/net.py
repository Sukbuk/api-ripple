"""A mock network for connector tests: routes by URL, ETag aware, and it records every request."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import yaml

from apiripple.config import Settings, clear_settings_cache
from apiripple.fetch.client import FetchClient
from apiripple.fetch.policy import FetchPolicy
from apiripple.path_safety import PATH_MARKER

Body = bytes | Callable[[], bytes]


class Net:
    def __init__(self) -> None:
        self.routes: dict[str, tuple[int, Body, str]] = {}
        self.requests: list[str] = []

    def serve(
        self, url: str, body: bytes | str, *, status: int = 200, ctype: str = "text/plain"
    ) -> None:
        self.routes[url] = (status, body.encode() if isinstance(body, str) else body, ctype)

    def hosts(self) -> set[str]:
        return {httpx.URL(u).host for u in self.requests}

    def transport(self) -> httpx.MockTransport:
        async def handler(request: httpx.Request) -> httpx.Response:
            url = str(request.url)
            self.requests.append(url)
            route = self.routes.get(url)
            if route is None:
                return httpx.Response(404, text="unmocked")
            status, body, ctype = route
            data = body() if callable(body) else body
            etag = '"' + hashlib.sha1(data).hexdigest()[:16] + '"'
            if status == 200 and request.headers.get("if-none-match") == etag:
                return httpx.Response(304, headers={"etag": etag})
            return httpx.Response(
                status, content=data, headers={"etag": etag, "content-type": ctype}
            )

        return httpx.MockTransport(handler)

    def client(self, settings: Settings) -> FetchClient:
        return FetchClient(
            user_agent=settings.user_agent,
            policy=FetchPolicy.unrestricted_for_tests(),
            max_concurrency=4,
            requests_per_second=500.0,
            max_retries=0,
            transport=self.transport(),
        )


def workspace(tmp_path: Path, monkeypatch: Any) -> Settings:
    """An empty workspace: no YAML sources, so only sources the test creates exist."""
    cfg, data = tmp_path / "config", tmp_path / "data"
    vault = data / "vault"
    for p in (cfg, data, vault):
        p.mkdir(parents=True, exist_ok=True)
    for p in (data, vault):
        (p / PATH_MARKER).write_text("test", encoding="utf-8")
    (cfg / "sources.yaml").write_text(
        yaml.safe_dump(
            {
                "toc_base_url": "https://toc.example.com",
                "page_base_url": "https://pages.example.com",
                "portal_base_url": "https://portal.example.com/en/docs",
                "sources": [],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    clear_settings_cache()
    settings = Settings(
        config_dir=cfg,
        data_dir=data,
        vault_dir=vault,
        graph_rebuild_after_run=False,
        max_concurrency=4,
        requests_per_second=500.0,
        max_retries=0,
    )
    monkeypatch.setattr("apiripple.config.get_settings", lambda: settings)
    return settings
