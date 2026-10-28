from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass
from typing import Any

import httpx

from apiripple.fetch.policy import FetchPolicy, FetchPolicyError


@dataclass
class FetchResult:
    url: str
    status_code: int
    body: bytes
    etag: str | None
    last_modified: str | None
    not_modified: bool = False
    error: str | None = None


class RateLimiter:
    def __init__(self, rate: float) -> None:
        self._interval = 1.0 / rate if rate > 0 else 0.0
        self._lock = asyncio.Lock()
        self._last = 0.0

    async def acquire(self) -> None:
        if self._interval <= 0:
            return
        async with self._lock:
            loop = asyncio.get_running_loop()
            now = loop.time()
            wait = self._interval - (now - self._last)
            if wait > 0:
                await asyncio.sleep(wait)
            self._last = loop.time()


class FetchClient:
    def __init__(
        self,
        *,
        user_agent: str,
        max_concurrency: int,
        requests_per_second: float,
        max_retries: int,
        policy: FetchPolicy,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if policy is None:
            raise FetchPolicyError("FetchClient requires a FetchPolicy")
        if policy.unrestricted and transport is None:
            raise FetchPolicyError("An unrestricted policy is only allowed with a test transport")
        self._policy = policy
        self._max_retries = max_retries
        self._semaphore = asyncio.Semaphore(max_concurrency)
        self._limiter = RateLimiter(requests_per_second)
        client_kwargs: dict[str, Any] = {
            "timeout": httpx.Timeout(60.0, connect=30.0),
            "headers": {"User-Agent": user_agent},
            "follow_redirects": True,
            # Redirects are requests too: a public URL must not be able to bounce us to a
            # private host.
            "event_hooks": {"request": [self._check_request]},
        }
        if transport is not None:
            client_kwargs["transport"] = transport
        else:
            client_kwargs["http2"] = True
        self._client = httpx.AsyncClient(**client_kwargs)

    async def _check_request(self, request: httpx.Request) -> None:
        self._policy.check(str(request.url))

    async def aclose(self) -> None:
        await self._client.aclose()

    async def get(
        self,
        url: str,
        *,
        etag: str | None = None,
        last_modified: str | None = None,
    ) -> FetchResult:
        try:
            self._policy.check(url)
        except FetchPolicyError as exc:
            return FetchResult(
                url=url,
                status_code=0,
                body=b"",
                etag=None,
                last_modified=None,
                error=str(exc),
            )
        headers: dict[str, str] = {}
        if etag:
            headers["If-None-Match"] = etag
        if last_modified:
            headers["If-Modified-Since"] = last_modified

        last_error = ""
        for attempt in range(self._max_retries + 1):
            async with self._semaphore:
                await self._limiter.acquire()
                try:
                    resp = await self._client.get(url, headers=headers)
                except FetchPolicyError as exc:  # a redirect hop was refused
                    return FetchResult(
                        url=url,
                        status_code=0,
                        body=b"",
                        etag=None,
                        last_modified=None,
                        error=str(exc),
                    )
                except httpx.HTTPError as exc:
                    last_error = str(exc)
                    if attempt >= self._max_retries:
                        return FetchResult(
                            url=url,
                            status_code=0,
                            body=b"",
                            etag=None,
                            last_modified=None,
                            error=last_error,
                        )
                    await asyncio.sleep(self._backoff(attempt))
                    continue

            if resp.status_code == 304:
                return FetchResult(
                    url=url,
                    status_code=304,
                    body=b"",
                    etag=resp.headers.get("etag"),
                    last_modified=resp.headers.get("last-modified"),
                    not_modified=True,
                )

            if resp.status_code in (429, 500, 502, 503, 504):
                if attempt >= self._max_retries:
                    return FetchResult(
                        url=url,
                        status_code=resp.status_code,
                        body=resp.content,
                        etag=resp.headers.get("etag"),
                        last_modified=resp.headers.get("last-modified"),
                        error=f"HTTP {resp.status_code}",
                    )
                await asyncio.sleep(self._backoff(attempt))
                continue

            if resp.status_code >= 400:
                return FetchResult(
                    url=url,
                    status_code=resp.status_code,
                    body=resp.content,
                    etag=resp.headers.get("etag"),
                    last_modified=resp.headers.get("last-modified"),
                    error=f"HTTP {resp.status_code}",
                )

            return FetchResult(
                url=url,
                status_code=resp.status_code,
                body=resp.content,
                etag=resp.headers.get("etag"),
                last_modified=resp.headers.get("last-modified"),
            )

        return FetchResult(
            url=url,
            status_code=0,
            body=b"",
            etag=None,
            last_modified=None,
            error=last_error or "unknown",
        )

    @staticmethod
    def _backoff(attempt: int) -> float:
        base = min(30.0, 2**attempt)
        return base + random.uniform(0, 0.5)


async def fetch_json(client: FetchClient, url: str) -> tuple[int, Any | None, str | None]:
    result = await client.get(url)
    if result.error or result.status_code != 200:
        return result.status_code, None, result.error or f"HTTP {result.status_code}"
    import json

    try:
        return 200, json.loads(result.body.decode("utf-8")), None
    except json.JSONDecodeError as exc:
        return result.status_code, None, str(exc)
