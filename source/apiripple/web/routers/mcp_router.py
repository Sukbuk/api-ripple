"""``POST /mcp`` (streamable HTTP, JSON replies) and the per-domain ``llms.txt`` files (A7)."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse

from apiripple.agent.llms import FILES, build_llms
from apiripple.agent.mcp import INVALID_REQUEST, PARSE_ERROR, _error, handle_payload
from apiripple.config import get_settings
from apiripple.registry.repo import NotFoundError
from apiripple.store.db import Store
from apiripple.web.security import (
    _host_ok,
    _origin_ok,
    auth_disabled,
    request_is_authenticated,
)

router = APIRouter(tags=["agent"])


def _store() -> Store:
    return Store(get_settings().db_path())


def _guard(request: Request) -> JSONResponse | None:
    """The same checks the ``/api`` guard makes: host, origin, JSON type, then the token."""
    bind = get_settings().ui_bind_host
    if not _host_ok(request, bind):
        return JSONResponse(status_code=403, content={"detail": "Host not allowed"})
    if not _origin_ok(request, bind, None):
        return JSONResponse(status_code=403, content={"detail": "Origin not allowed"})
    if not auth_disabled() and not request_is_authenticated(request):
        return JSONResponse(status_code=401, content={"detail": "Invalid or missing API token"})
    return None


@router.post("/mcp", include_in_schema=False)
async def mcp_endpoint(request: Request) -> Response:
    denied = _guard(request)
    if denied:
        return denied
    content_type = (request.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        return JSONResponse(status_code=415, content={"detail": "JSON content type required"})
    try:
        payload: Any = json.loads(await request.body())
    except ValueError:
        return JSONResponse(_error(None, PARSE_ERROR, "Parse error"))
    reply = handle_payload(payload, _store)
    if reply is None:
        return Response(status_code=202)
    if isinstance(reply, dict) and reply.get("error", {}).get("code") == INVALID_REQUEST:
        return JSONResponse(reply, status_code=400)
    return JSONResponse(reply)


def _llms_route(name: str) -> None:
    @router.get(f"/api/registry/domains/{{domain_id}}/{name}", include_in_schema=False)
    def llms_file(domain_id: str) -> PlainTextResponse:
        try:
            files = build_llms(_store(), domain_id)
        except NotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return PlainTextResponse(files[name], media_type="text/plain; charset=utf-8")

    llms_file.__name__ = f"llms_{name.replace('-', '_').replace('.', '_')}"


for _name in FILES:
    _llms_route(_name)
