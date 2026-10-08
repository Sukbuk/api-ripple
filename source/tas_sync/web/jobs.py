from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

from tas_sync.config import get_settings
from tas_sync.ontology.export import export_cypher, export_graphml, export_jsonld, export_turtle
from tas_sync.ontology.project import rebuild_graph
from tas_sync.reparse import reparse_all
from tas_sync.run import run_sync
from tas_sync.store.db import Store, utc_now_iso

JOB_KINDS = frozenset({"sync", "reparse", "graph_rebuild", "neo4j_sync", "export"})


@dataclass
class JobEvent:
    type: str
    job_id: int | None = None
    payload: dict[str, Any] = field(default_factory=dict)

    def to_sse(self) -> str:
        return f"data: {json.dumps({'type': self.type, 'job_id': self.job_id, **self.payload})}\n\n"


class EventBus:
    def __init__(self) -> None:
        self._subscribers: list[asyncio.Queue[JobEvent]] = []
        self._lock = asyncio.Lock()

    async def subscribe(self) -> AsyncIterator[JobEvent]:
        queue: asyncio.Queue[JobEvent] = asyncio.Queue()
        async with self._lock:
            self._subscribers.append(queue)
        try:
            while True:
                event = await queue.get()
                yield event
        finally:
            async with self._lock:
                if queue in self._subscribers:
                    self._subscribers.remove(queue)

    async def publish(self, event: JobEvent) -> None:
        async with self._lock:
            subs = list(self._subscribers)
        for q in subs:
            await q.put(event)


event_bus = EventBus()
_job_lock = asyncio.Lock()
_worker_task: asyncio.Task[None] | None = None


def _store() -> Store:
    settings = get_settings()
    return Store(settings.db_path())


async def _run_job(job_id: int) -> None:
    store = _store()
    job = store.get_job(job_id)
    if not job:
        return
    kind = job["kind"]
    params = job["params"]
    store.update_job(job_id, status="running", started_at=utc_now_iso(), message=f"Running {kind}")
    await event_bus.publish(JobEvent("job_updated", job_id, {"status": "running", "kind": kind}))
    try:
        if store.is_job_cancelled(job_id):
            raise asyncio.CancelledError()
        if kind == "sync":
            sources = params.get("sources")

            def _progress(done: int, total: int, message: str) -> None:
                store.update_job(
                    job_id,
                    progress={"pages_done": done, "pages_total": total, "message": message},
                    message=message,
                )
                if store.is_job_cancelled(job_id):
                    raise asyncio.CancelledError()

            code = await run_sync(source_filter=sources, progress_callback=_progress)
            store.update_job(job_id, progress={"exit_code": code})
        elif kind == "reparse":
            limit = params.get("limit")
            code = reparse_all(limit=limit)
            store.update_job(job_id, progress={"exit_code": code})
        elif kind == "graph_rebuild":
            code = rebuild_graph()
            settings = get_settings()
            if settings.neo4j_auto_sync:
                from tas_sync.graph.neo4j_store import push_to_neo4j

                push_to_neo4j()
            store.update_job(job_id, progress={"exit_code": code})
        elif kind == "neo4j_sync":
            from tas_sync.graph.neo4j_store import push_to_neo4j

            stats = push_to_neo4j()
            store.update_job(job_id, progress=stats)
        elif kind == "export":
            settings = get_settings()
            fmt = params.get("format", "graphml")
            out = settings.resolved_data_dir() / "exports"
            out.mkdir(parents=True, exist_ok=True)
            if fmt == "graphml":
                export_graphml(out / "graph.graphml", settings)
            elif fmt == "jsonld":
                export_jsonld(out / "graph.jsonld", settings)
            elif fmt == "turtle":
                export_turtle(out / "graph.ttl", settings)
            elif fmt == "cypher":
                export_cypher(out / "graph.cypher", settings)
            else:
                raise ValueError(f"Unknown export format: {fmt}")
            store.update_job(job_id, progress={"path": str(out), "format": fmt})
        else:
            raise ValueError(f"Unknown job kind: {kind}")
        store.update_job(job_id, status="completed", finished_at=utc_now_iso(), message="done")
        await event_bus.publish(JobEvent("job_completed", job_id, {"kind": kind}))
    except asyncio.CancelledError:
        store.update_job(job_id, status="cancelled", finished_at=utc_now_iso(), message="cancelled")
        await event_bus.publish(JobEvent("job_cancelled", job_id, {"kind": kind}))
    except Exception as exc:  # noqa: BLE001 — job runner must record any failure
        store.update_job(
            job_id,
            status="failed",
            finished_at=utc_now_iso(),
            message=str(exc)[:500],
        )
        await event_bus.publish(JobEvent("job_failed", job_id, {"kind": kind, "error": str(exc)[:200]}))


async def _worker_loop() -> None:
    while True:
        store = _store()
        active = store.active_job()
        if active and active["status"] == "queued":
            async with _job_lock:
                await _run_job(int(active["id"]))
        await asyncio.sleep(0.5)


def ensure_worker_started() -> None:
    global _worker_task
    if _worker_task is None or _worker_task.done():
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        _worker_task = loop.create_task(_worker_loop())


async def enqueue_job(kind: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    if kind not in JOB_KINDS:
        raise ValueError(f"Invalid job kind: {kind}")
    store = _store()
    if store.active_job():
        return {"status": "busy", "job": store.active_job()}
    job_id = store.create_job(kind, params or {})
    ensure_worker_started()
    await event_bus.publish(JobEvent("job_queued", job_id, {"kind": kind}))
    job = store.get_job(job_id)
    return {"status": "queued", "job": job}


async def cancel_job(job_id: int) -> dict[str, Any]:
    store = _store()
    job = store.get_job(job_id)
    if not job:
        return {"status": "not_found"}
    store.request_job_cancel(job_id)
    if job.get("run_id"):
        store.request_run_cancel(int(job["run_id"]))
    await event_bus.publish(JobEvent("job_cancel_requested", job_id, {}))
    return {"status": "ok"}
