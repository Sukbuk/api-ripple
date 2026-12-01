from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from apiripple import __version__
from apiripple.brand import API_TOKEN_HEADER, APP_NAME
from apiripple.config import get_settings
from apiripple.plugins.graph import register_graph_plugin
from apiripple.registry.repo import RegistryError
from apiripple.registry.urls import HostNotAllowedError, UnsafeUrlError
from apiripple.store.db import Store
from apiripple.sync_lock import SourceBusyError
from apiripple.web.api_v1 import ApiV1MirrorMiddleware, attach_openapi_v1_aliases
from apiripple.web.jobs import start_job_worker, stop_job_worker
from apiripple.web.retention import run_retention
from apiripple.web.routers.ai_router import router as ai_router
from apiripple.web.routers.changes_router import router as changes_router
from apiripple.web.routers.cms_router import router as cms_router
from apiripple.web.routers.coaching_router import router as coaching_router
from apiripple.web.routers.config_router import router as config_router
from apiripple.web.routers.customers_router import router as customers_router
from apiripple.web.routers.intel_router import router as intel_router
from apiripple.web.routers.jobs_router import events_router
from apiripple.web.routers.jobs_router import router as jobs_router
from apiripple.web.routers.links_router import router as links_router
from apiripple.web.routers.mcp_router import router as mcp_router
from apiripple.web.routers.notifications_router import router as notifications_router
from apiripple.web.routers.postman_router import router as postman_router
from apiripple.web.routers.registry_router import router as registry_router
from apiripple.web.routers.schedule_router import router as schedule_router
from apiripple.web.routers.sources_router import router as sources_router
from apiripple.web.routers.system_router import mount_spa
from apiripple.web.routers.system_router import router as system_router
from apiripple.web.routers.targets_router import router as targets_router
from apiripple.web.routers.vault_router import router as vault_router
from apiripple.web.scheduler import init_scheduler, shutdown_scheduler
from apiripple.web.security import LocalApiGuardMiddleware, api_token, auth_disabled
from apiripple.web.security_headers import SecurityHeadersMiddleware


def _import_registry(store: Store) -> None:
    """Idempotent bootstrap of ``sources.yaml`` into the registry; never blocks startup."""
    import logging

    from apiripple.config import load_sources
    from apiripple.registry.importer import import_aps_sources

    log = logging.getLogger(__name__)
    try:
        result = import_aps_sources(store, load_sources())
    except Exception:  # noqa: BLE001
        log.exception("Registry import from sources.yaml failed")
        return
    if result.changed:
        log.info("Registry import created %d sources", len(result.created))


@asynccontextmanager
async def _lifespan(app: FastAPI):
    settings = get_settings()
    from apiripple.logging_config import configure_logging

    configure_logging(settings.resolved_data_dir())
    # A fresh desktop install never runs `apiripple init`; copy default config files that are
    # missing. Existing files (including a dev checkout's config/) are never overwritten.
    from apiripple.workspace import ensure_workspace_layout, seed_config_templates

    ensure_workspace_layout(settings)
    seed_config_templates(settings.resolved_config_dir(), settings.repo_root)
    store = Store(settings.db_path())
    store.init_schema()
    store.recover_on_startup()
    _import_registry(store)
    run_retention()
    loop = asyncio.get_running_loop()
    start_job_worker(loop)
    init_scheduler()
    from apiripple.web.scheduler import catch_up_schedule_if_due

    catch_up_schedule_if_due()
    register_graph_plugin(app)
    mount_spa(app)
    if not auth_disabled():
        print(
            f"{APP_NAME} API token: {api_token()}\n"
            f"  Paste it in the browser when asked; scripts send it in {API_TOKEN_HEADER}."
        )
    try:
        yield
    finally:
        import os

        from apiripple.sync_lock import release_sync_lock

        await stop_job_worker()
        shutdown_scheduler()
        store.interrupt_on_shutdown()
        release_sync_lock(store, os.getpid())


app = FastAPI(title=f"{APP_NAME} dashboard", lifespan=_lifespan, version=__version__)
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
async def validation_problem_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    # Never echo the submitted values: a rejected field can be a secret the user just typed.
    errors = [
        {k: v for k, v in e.items() if k not in ("input", "ctx", "url")} for e in exc.errors()
    ]
    return _problem_response(422, title="Validation error", detail=str(errors))


def _registry_problem(status: int, code: str, detail: str, **extra: object) -> JSONResponse:
    """RFC 9457 body with a stable machine-readable ``code`` member."""
    body = {
        "type": "about:blank",
        "title": code,
        "status": status,
        "detail": detail,
        "code": code,
        **extra,
    }
    return JSONResponse(status_code=status, content=body, media_type="application/problem+json")


@app.exception_handler(RegistryError)
async def registry_problem_handler(_request: Request, exc: RegistryError) -> JSONResponse:
    return _registry_problem(exc.status, exc.code, str(exc))


@app.exception_handler(SourceBusyError)
async def source_busy_handler(_request: Request, exc: SourceBusyError) -> JSONResponse:
    return _registry_problem(
        exc.status, exc.code, str(exc), source_id=exc.source_id, active_run_id=exc.active_run_id
    )


@app.exception_handler(UnsafeUrlError)
@app.exception_handler(HostNotAllowedError)
async def url_problem_handler(
    _request: Request, exc: UnsafeUrlError | HostNotAllowedError
) -> JSONResponse:
    return _registry_problem(422, exc.code, str(exc))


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
app.include_router(registry_router)
app.include_router(schedule_router)
app.include_router(jobs_router)
app.include_router(events_router)
app.include_router(links_router)
app.include_router(changes_router)
app.include_router(customers_router)
app.include_router(vault_router)
app.include_router(notifications_router)
app.include_router(mcp_router)
app.include_router(intel_router)
app.include_router(ai_router)
app.include_router(postman_router)
app.include_router(coaching_router)
app.include_router(cms_router)
app.include_router(system_router)
