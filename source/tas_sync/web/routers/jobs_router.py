from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from tas_sync.config import get_settings
from tas_sync.store.db import Store
from tas_sync.web.jobs import cancel_job, enqueue_job, ensure_worker_started, event_bus

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

HEARTBEAT_S = 15.0


class JobCreate(BaseModel):
    kind: str
    params: dict[str, Any] = Field(default_factory=dict)


@router.get("")
def list_jobs(limit: int = 50, status: str | None = None) -> list[dict[str, Any]]:
    store = Store(get_settings().db_path())
    return store.list_jobs(limit, status=status)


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


@router.post("/{job_id}/cancel", status_code=202)
async def api_cancel_job(job_id: int, response: Response) -> dict[str, Any]:
    result = await cancel_job(job_id)
    if result.get("status") == "not_found":
        raise HTTPException(status_code=404, detail="Job not found")
    if result.get("status") == "already_finished":
        raise HTTPException(status_code=409, detail={"error": "already_finished", "job": result.get("job")})
    return result


@router.get("/{job_id}")
def get_job(job_id: int) -> dict[str, Any]:
    store = Store(get_settings().db_path())
    job = store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@router.get("/{job_id}/logs")
def job_logs(job_id: int, after: int = 0, limit: int = 200) -> dict[str, Any]:
    store = Store(get_settings().db_path())
    if not store.get_job(job_id):
        raise HTTPException(status_code=404, detail="Job not found")
    return {"logs": store.list_job_logs(job_id, after_id=after, limit=limit)}


@router.get("/{job_id}/events")
async def job_events(job_id: int) -> StreamingResponse:
    store = Store(get_settings().db_path())
    terminal = frozenset({"completed", "failed", "cancelled", "partial", "interrupted"})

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
            if job["status"] in terminal:
                break
            await asyncio.sleep(1)

    return StreamingResponse(_stream(), media_type="text/event-stream")


events_router = APIRouter(prefix="/api/events", tags=["events"])


@events_router.get("")
async def global_events(request: Request) -> StreamingResponse:
    last_id = int(request.headers.get("last-event-id") or 0)
    store = Store(get_settings().db_path())

    async def _stream():
        yield event_bus.snapshot_sse(store.active_job())
        # Fresh connections get snapshot only; replay when the client sends Last-Event-ID.
        replay_from = last_id if last_id > 0 else -1
        agen = event_bus.subscribe(replay_after=replay_from)
        iterator = agen.__aiter__()
        while True:
            try:
                line = await asyncio.wait_for(iterator.__anext__(), timeout=HEARTBEAT_S)
                yield line
            except asyncio.TimeoutError:
                yield ": heartbeat\n\n"
            except StopAsyncIteration:
                break

    return StreamingResponse(
        _stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
