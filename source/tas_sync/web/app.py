from __future__ import annotations

import asyncio
import json

from fastapi import FastAPI
from fastapi.responses import StreamingResponse

from tas_sync.config import get_settings
from tas_sync.store.db import Store
from tas_sync.web.routers.changes_router import router as changes_router
from tas_sync.web.routers.config_router import router as config_router
from tas_sync.web.routers.graph_router import cypher_router, ontology_router, router as graph_router
from tas_sync.web.routers.jobs_router import events_router, router as jobs_router
from tas_sync.web.routers.schedule_router import router as schedule_router
from tas_sync.web.routers.sources_router import router as sources_router
from tas_sync.web.routers.system_router import mount_spa, router as system_router
from tas_sync.web.scheduler import init_scheduler

app = FastAPI(title="tas-sync dashboard")


@app.on_event("startup")
def _startup() -> None:
    settings = get_settings()
    Store(settings.db_path()).init_schema()
    init_scheduler()


app.include_router(config_router)
app.include_router(sources_router)
app.include_router(schedule_router)
app.include_router(jobs_router)
app.include_router(events_router)
app.include_router(graph_router)
app.include_router(cypher_router)
app.include_router(ontology_router)
app.include_router(changes_router)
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


mount_spa(app)
