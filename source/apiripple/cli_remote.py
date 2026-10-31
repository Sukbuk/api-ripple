from __future__ import annotations

from typing import Any

import httpx

from apiripple import envvars
from apiripple.brand import API_TOKEN_HEADER


def api_base_url() -> str | None:
    raw = envvars.get("API_URL").strip().rstrip("/")
    return raw or None


def api_headers() -> dict[str, str]:
    headers: dict[str, str] = {"Accept": "application/json"}
    token = envvars.get("API_TOKEN").strip()
    if token:
        headers[API_TOKEN_HEADER] = token
    return headers


def remote_request(method: str, path: str, **kwargs: Any) -> httpx.Response:
    base = api_base_url()
    if not base:
        raise RuntimeError("APIRIPPLE_API_URL is not set")
    url = f"{base}{path}"
    with httpx.Client(timeout=60.0, headers=api_headers()) as client:
        return client.request(method, url, **kwargs)


def remote_status_json() -> dict[str, Any]:
    response = remote_request("GET", "/api/v1/system/health")
    response.raise_for_status()
    return response.json()


def remote_enqueue_sync(source: list[str] | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"kind": "sync"}
    if source:
        body["params"] = {"source": source}
    response = remote_request("POST", "/api/v1/jobs", json=body)
    response.raise_for_status()
    return response.json()
