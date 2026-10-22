from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import StreamingResponse

from tas_sync.config import get_settings
from tas_sync.plugins.graph import register_graph_plugin
from tas_sync.store.db import Store
from tas_sync.web.jobs import event_bus, start_job_worker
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
from tas_sync.web.scheduler import init_scheduler
from tas_sync.web.security import LocalApiGuardMiddleware, api_token, auth_disabled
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
    yield


app = FastAPI(title="tas-sync dashboard", lifespan=_lifespan)

_settings = get_settings()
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
