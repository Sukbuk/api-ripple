from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from tas_sync.config import get_settings
from tas_sync.store.db import Store
from tas_sync.web.jobs import cancel_job, enqueue_job, ensure_worker_started, event_bus

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


class JobCreate(BaseModel):
    kind: str
    params: dict[str, Any] = Field(default_factory=dict)


@router.get("")
def list_jobs(limit: int = 50) -> list[dict[str, Any]]:
    store = Store(get_settings().db_path())
    return store.list_jobs(limit)


@router.get("/active")
def active_job() -> dict[str, Any]:
    store = Store(get_settings().db_path())
    job = store.active_job()
    return {"job": job}


@router.post("", status_code=201)
async def create_job(body: JobCreate) -> dict[str, Any]:
    ensure_worker_started()
    try:
        result = await enqueue_job(body.kind, body.params)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if result.get("status") == "busy":
        raise HTTPException(
            status_code=409,
            detail={"error": "job_active", "job": result.get("job")},
        )
    return result


@router.post("/{job_id}/cancel")
async def api_cancel_job(job_id: int) -> dict[str, Any]:
    return await cancel_job(job_id)


@router.get("/{job_id}")
def get_job(job_id: int) -> dict[str, Any]:
    store = Store(get_settings().db_path())
    job = store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/{job_id}/events")
async def job_events(job_id: int) -> StreamingResponse:
    store = Store(get_settings().db_path())

    async def _stream():
        last = ""
        while True:
            job = store.get_job(job_id)
            if not job:
                break
            line = json.dumps(job)
            if line != last:
                yield f"data: {line}\n\n"
                last = line
            if job["status"] in ("completed", "failed", "cancelled"):
                break
            import asyncio

            await asyncio.sleep(1)

    return StreamingResponse(_stream(), media_type="text/event-stream")


events_router = APIRouter(prefix="/api/events", tags=["events"])


@events_router.get("")
async def global_events() -> StreamingResponse:
    async def _stream():
        async for event in event_bus.subscribe():
            yield event.to_sse()

    return StreamingResponse(_stream(), media_type="text/event-stream")
