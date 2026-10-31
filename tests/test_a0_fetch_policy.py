"""A0: the fetch policy is mandatory and also applies to redirects."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from apiripple.config import Settings
from apiripple.fetch.client import FetchClient
from apiripple.fetch.policy import FetchPolicy, FetchPolicyError


def _client(policy, transport=None) -> FetchClient:
    return FetchClient(
        user_agent="t",
        max_concurrency=1,
        requests_per_second=0,
        max_retries=0,
        policy=policy,
        transport=transport,
    )


def test_client_cannot_be_built_without_a_policy() -> None:
    with pytest.raises(TypeError):
        FetchClient(user_agent="t", max_concurrency=1, requests_per_second=0, max_retries=0)  # type: ignore[call-arg]
    with pytest.raises(FetchPolicyError):
        _client(None)


def test_unrestricted_policy_is_refused_for_a_real_network_client() -> None:
    with pytest.raises(FetchPolicyError):
        _client(FetchPolicy.unrestricted_for_tests())


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "sources.yaml").write_text(
        "toc_base_url: https://toc.example.com\npage_base_url: https://page.example.com\n"
        "portal_base_url: https://portal.example.com\nsources: []\n",
        encoding="utf-8",
    )
    return Settings(
        config_dir=tmp_path / "config", data_dir=tmp_path / "data", vault_dir=tmp_path / "v"
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url",
    ["http://127.0.0.1/x", "http://10.0.0.5/x", "https://evil.test/x", "file:///etc/passwd"],
)
async def test_policy_blocks_private_unknown_and_non_http_urls(
    settings: Settings, url: str
) -> None:
    hits: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        hits.append(str(request.url))
        return httpx.Response(200, text="ok")

    client = _client(FetchPolicy.from_settings(settings), httpx.MockTransport(handler))
    try:
        result = await client.get(url)
    finally:
        await client.aclose()
    assert result.error and result.status_code == 0
    assert hits == []  # nothing left the process


@pytest.mark.asyncio
async def test_policy_allows_a_configured_host(settings: Settings) -> None:
    client = _client(
        FetchPolicy.from_settings(settings),
        httpx.MockTransport(lambda r: httpx.Response(200, text="ok")),
    )
    try:
        result = await client.get("https://toc.example.com/a.json")
    finally:
        await client.aclose()
    assert result.status_code == 200 and result.error is None


@pytest.mark.asyncio
async def test_redirect_to_a_private_host_is_refused(settings: Settings) -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.host)
        if request.url.host == "toc.example.com":
            return httpx.Response(302, headers={"location": "http://127.0.0.1:9/secret"})
        return httpx.Response(200, text="secret")

    client = _client(FetchPolicy.from_settings(settings), httpx.MockTransport(handler))
    try:
        result = await client.get("https://toc.example.com/a.json")
    finally:
        await client.aclose()
    assert result.error and "Blocked host" in result.error
    assert seen == ["toc.example.com"]
