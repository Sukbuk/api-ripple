from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from apiripple import envvars
from apiripple.brand import API_TOKEN_HEADER, LEGACY_API_TOKEN_HEADER

SESSION_COOKIE = "apiripple_session"

_api_token: str | None = None


def api_token() -> str:
    global _api_token
    if _api_token is None:
        env = envvars.get("API_TOKEN").strip()
        _api_token = env if env else secrets.token_urlsafe(32)
    return _api_token


def session_cookie_value() -> str:
    """Derived from the token, so the token itself never has to be handed to the browser."""
    return hmac.new(api_token().encode(), b"apiripple-session-v1", hashlib.sha256).hexdigest()


def token_matches(supplied: str | None) -> bool:
    return bool(supplied) and hmac.compare_digest(supplied, api_token())


def request_is_authenticated(request: Request) -> bool:
    """A valid token header (CLI, scripts) or the cookie set by POST /api/system/session."""
    if token_matches(_extract_token(request)):
        return True
    cookie = request.cookies.get(SESSION_COOKIE)
    return bool(cookie) and hmac.compare_digest(cookie, session_cookie_value())


def reset_api_token_for_tests() -> None:
    global _api_token
    _api_token = None


def auth_disabled() -> bool:
    flag = envvars.get("DISABLE_API_AUTH").strip().lower()
    if flag in ("1", "true", "yes"):
        return True
    if envvars.get("API_TOKEN").strip():
        return False
    bind = envvars.get("UI_BIND_HOST").strip()
    if not bind:
        from apiripple.config import get_settings

        bind = get_settings().ui_bind_host
    return bind.strip().lower() in {"127.0.0.1", "localhost", "::1"}


def _allowed_hosts(bind_host: str) -> set[str]:
    hosts = {"localhost", "127.0.0.1", "::1", bind_host.split(":")[0].lower()}
    if bind_host == "0.0.0.0":
        hosts.update({"localhost", "127.0.0.1"})
    extra = envvars.get("TEST_ALLOW_HOSTS")
    for item in extra.split(","):
        item = item.strip().lower()
        if item:
            hosts.add(item)
    return hosts


def _host_ok(request: Request, bind_host: str) -> bool:
    host = (request.headers.get("host") or "").split(":")[0].lower()
    if not host:
        return False
    return host in _allowed_hosts(bind_host)


def _origin_ok(request: Request, bind_host: str, port: int | None) -> bool:
    origin = request.headers.get("origin")
    if not origin:
        site = (request.headers.get("sec-fetch-site") or "").lower()
        if site in ("cross-site", "cross-origin"):
            return False
        return True
    allowed_prefixes = {
        "http://localhost:",
        "http://127.0.0.1:",
        "http://[::1]:",
    }
    if any(origin.startswith(p) for p in allowed_prefixes):
        return True
    if envvars.get("ALLOW_DEV_ORIGIN").strip() in ("1", "true", "yes"):
        if origin.startswith("http://localhost:5173") or origin.startswith("http://127.0.0.1:5173"):
            return True
    return False


def _json_body_ok(request: Request) -> bool:
    if request.method not in ("POST", "PUT", "PATCH"):
        return True
    content_length = request.headers.get("content-length")
    if content_length in (None, "0"):
        return True
    content_type = (request.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
    if not content_type:
        return False
    return content_type in ("application/json", "multipart/form-data")


def is_loopback_bind(bind_host: str) -> bool:
    return bind_host.strip().lower() in {"127.0.0.1", "localhost", "::1"}


def _extract_token(request: Request) -> str | None:
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    header = request.headers.get(API_TOKEN_HEADER) or request.headers.get(LEGACY_API_TOKEN_HEADER)
    if header:
        return header.strip()
    return None


class LocalApiGuardMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: Callable, *, bind_host: str, port: int = 8765) -> None:
        super().__init__(app)
        self.bind_host = bind_host
        self.port = port

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path
        if not path.startswith("/api"):
            return await call_next(request)

        if not _host_ok(request, self.bind_host):
            return JSONResponse(status_code=403, content={"detail": "Host not allowed"})

        if request.method not in ("GET", "HEAD", "OPTIONS"):
            if not _origin_ok(request, self.bind_host, self.port):
                return JSONResponse(status_code=403, content={"detail": "Origin not allowed"})
            if not _json_body_ok(request):
                return JSONResponse(
                    status_code=415,
                    content={"detail": "JSON content type required"},
                )

        if path == "/api/system/session":
            return await call_next(request)

        if auth_disabled():
            return await call_next(request)

        if not request_is_authenticated(request):
            return JSONResponse(status_code=401, content={"detail": "Invalid or missing API token"})

        return await call_next(request)
