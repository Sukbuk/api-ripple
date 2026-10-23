from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from tas_sync.config import get_settings
from tas_sync.plugins.graph import register_graph_plugin
from tas_sync.store.db import Store
from tas_sync.web.jobs import event_bus, start_job_worker, stop_job_worker
from tas_sync.web.retention import run_retention
from tas_sync.web.routers.changes_router import router as changes_router
from tas_sync.web.routers.vault_router import router as vault_router
from tas_sync.web.routers.config_router import router as config_router
from tas_sync.web.routers.jobs_router import events_router, router as jobs_router
from tas_sync.web.routers.links_router import router as links_router
from tas_sync.web.routers.schedule_router import router as schedule_router
from tas_sync.web.routers.sources_router import router as sources_router
from tas_sync.web.routers.targets_router import router as targets_router
from tas_sync.web.routers.system_router import mount_spa, router as system_router
from tas_sync.web.scheduler import init_scheduler, shutdown_scheduler
from tas_sync.web.security import LocalApiGuardMiddleware, api_token, auth_disabled
from tas_sync.web.api_v1 import ApiV1MirrorMiddleware, attach_openapi_v1_aliases
from tas_sync.web.security_headers import SecurityHeadersMiddleware


@asynccontextmanager
async def _lifespan(app: FastAPI):
    settings = get_settings()
    store = Store(settings.db_path())
    store.init_schema()
    store.recover_on_startup()
    run_retention()
    loop = asyncio.get_running_loop()
    start_job_worker(loop)
    init_scheduler()
    register_graph_plugin(app)
    mount_spa(app)
    if not auth_disabled():
        print(f"tas-sync API token (use X-TAS-API-Token header): {api_token()}")
    try:
        yield
    finally:
        import os

        from tas_sync.sync_lock import release_sync_lock

        await stop_job_worker()
        shutdown_scheduler()
        release_sync_lock(store, os.getpid())


app = FastAPI(title="tas-sync dashboard", lifespan=_lifespan, version="1.0.0")
attach_openapi_v1_aliases(app)


def _problem_response(
    status: int,
    *,
    title: str,
    detail: str | None = None,
    type_uri: str = "about:blank",
) -> JSONResponse:
    body: dict[str, object] = {
        "type": type_uri,
        "title": title,
        "status": status,
    }
    if detail:
        body["detail"] = detail
    return JSONResponse(status_code=status, content=body, media_type="application/problem+json")


@app.exception_handler(StarletteHTTPException)
async def http_problem_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    if isinstance(exc.detail, dict):
        title = str(exc.detail.get("error") or exc.detail.get("title") or "HTTP error")
        body: dict[str, object] = {
            "type": "about:blank",
            "title": title,
            "status": exc.status_code,
            "detail": exc.detail,
        }
        for key, value in exc.detail.items():
            if key not in body:
                body[key] = value
        return JSONResponse(
            status_code=exc.status_code,
            content=body,
            media_type="application/problem+json",
        )
    detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
    return _problem_response(exc.status_code, title=detail, detail=detail)


@app.exception_handler(RequestValidationError)
async def validation_problem_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    return _problem_response(422, title="Validation error", detail=str(exc.errors()))


@app.get("/healthz", include_in_schema=False)
def root_healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/readyz", include_in_schema=False)
def root_readyz() -> dict[str, object]:
    settings = get_settings()
    if not settings.db_path().is_file():
        return _problem_response(503, title="not ready", detail="database missing")
    return {"status": "ready"}


_settings = get_settings()
app.add_middleware(ApiV1MirrorMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(LocalApiGuardMiddleware, bind_host=_settings.ui_bind_host, port=8765)

app.include_router(config_router)
app.include_router(sources_router)
app.include_router(targets_router)
app.include_router(schedule_router)
app.include_router(jobs_router)
app.include_router(events_router)
app.include_router(links_router)
app.include_router(changes_router)
app.include_router(vault_router)
app.include_router(system_router)


@app.get("/api/runs/{run_id}/events")
async def api_run_events(run_id: int) -> StreamingResponse:
    settings = get_settings()
    store = Store(settings.db_path())

    async def _stream():
        last = ""
        while True:
            with store.connect() as conn:
                row = conn.execute(
                    "SELECT pages_done, pages_total, message, cancelled FROM run_progress WHERE run_id = ?",
                    (run_id,),
                ).fetchone()
            if row:
                payload = dict(row)
                line = json.dumps(payload)
                if line != last:
                    yield f"data: {line}\n\n"
                    last = line
                if payload["pages_total"] and payload["pages_done"] >= payload["pages_total"]:
                    break
            await asyncio.sleep(1)

    return StreamingResponse(_stream(), media_type="text/event-stream")
