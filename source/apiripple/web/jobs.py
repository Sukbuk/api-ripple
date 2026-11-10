from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any

logger = logging.getLogger(__name__)

from apiripple.config import get_settings
from apiripple.features import allowed_job_kinds
from apiripple.ontology.export import export_cypher, export_graphml, export_jsonld, export_turtle
from apiripple.ontology.project import rebuild_graph
from apiripple.reparse import reparse_all
from apiripple.run import run_sync
from apiripple.sources.scope import SourceScope
from apiripple.store.db import Store, utc_now_iso
from apiripple.web.event_bus import JobEvent, event_bus
from apiripple.web.progress import JobCancelled, ProgressReporter


def JOB_KINDS() -> frozenset[str]:
    return allowed_job_kinds()


_cancel_tokens: dict[int, threading.Event] = {}
_job_lock = asyncio.Lock()
_worker_task: asyncio.Task[None] | None = None
_main_loop: asyncio.AbstractEventLoop | None = None


def _store() -> Store:
    return Store(get_settings().db_path())


def _error(code: str, message: str, hint: str = "", retryable: bool = True) -> dict[str, Any]:
    return {"code": code, "message": message, "hint": hint, "retryable": retryable}


def _finish_job(
    store: Store,
    loop: asyncio.AbstractEventLoop,
    job_id: int,
    kind: str,
    *,
    status: str,
    result: dict[str, Any] | None = None,
    error: dict[str, Any] | None = None,
    message: str = "done",
) -> None:
    store.update_job(
        job_id,
        status=status,
        finished_at=utc_now_iso(),
        message=message,
        result_json=result or {},
        error_json=error,
    )
    event_name = {
        "completed": "job_completed",
        "partial": "job_partial",
        "failed": "job_failed",
        "cancelled": "job_cancelled",
    }.get(status, "job_completed")
    payload: dict[str, Any] = {"kind": kind}
    if result:
        payload["result"] = result
    if error:
        payload["error"] = error
    event_bus.publish_threadsafe(loop, JobEvent(event_name, job_id, payload))
    if status == "failed":
        from apiripple.notify.hub import emit_notification_event

        emit_notification_event(
            store,
            "run.failed",
            {"job_id": job_id, "kind": kind, "error": error},
            dedupe_key=f"run.failed:{job_id}",
        )


def _execute_job(job_id: int, loop: asyncio.AbstractEventLoop) -> None:
    store = _store()
    job = store.get_job(job_id)
    if not job:
        return
    kind = job["kind"]
    params = job["params"]
    token = threading.Event()
    _cancel_tokens[job_id] = token
    reporter = ProgressReporter(
        job_id=job_id,
        store=store,
        loop=loop,
        bus=event_bus,
        cancel_event=token,
    )
    store.update_job(job_id, status="running", started_at=utc_now_iso(), message=f"Running {kind}")
    event_bus.publish_threadsafe(
        loop, JobEvent("job_started", job_id, {"kind": kind, "status": "running"})
    )
    exit_code = 0
    result: dict[str, Any] = {}
    try:
        reporter.check_cancel()
        if kind == "sync":
            sources = params.get("sources")
            scope_raw = params.get("scope")
            scope_obj = SourceScope.from_json(scope_raw) if isinstance(scope_raw, dict) else None

            def _progress(done: int, total: int, message: str) -> None:
                reporter.advance(0, message=message)
                store.update_job(
                    job_id,
                    progress={
                        "done": done,
                        "total": total,
                        "unit": "pages",
                        "pct": round(100.0 * done / total, 1) if total else None,
                        "message": message,
                    },
                )

            exit_code = asyncio.run(
                run_sync(
                    source_filter=sources,
                    sync_scope=scope_obj,
                    progress_callback=_progress,
                    job_id=job_id,
                    reporter=reporter,
                    trigger=str(params.get("trigger") or "manual"),
                )
            )
            result = {"exit_code": exit_code}
        elif kind == "reparse":
            limit = params.get("limit")
            exit_code = reparse_all(limit=limit, reporter=reporter)
            result = {"exit_code": exit_code}
        elif kind == "graph_rebuild":
            exit_code = rebuild_graph(reporter=reporter, push_neo4j=None)
            result = {"exit_code": exit_code}
        elif kind == "neo4j_sync":
            from apiripple.graph.neo4j_store import push_to_neo4j

            stats = push_to_neo4j(reporter=reporter, cancel_check=token.is_set)
            result = stats
        elif kind == "export":
            settings = get_settings()
            fmt = params.get("format", "graphml")
            reporter.phase("collect", index=0, count=2, label="Collecting graph", unit="step")
            entities, edges = store.count_graph_rows()
            reporter.advance(1, message=f"Collecting {entities} entities, {edges} edges")
            reporter.phase("write", index=1, count=2, label="Writing export", unit="step")
            out = settings.resolved_data_dir() / "exports"
            out.mkdir(parents=True, exist_ok=True)
            path_map = {
                "graphml": out / "graph.graphml",
                "jsonld": out / "graph.jsonld",
                "turtle": out / "graph.ttl",
                "cypher": out / "graph.cypher",
            }
            if fmt not in path_map:
                raise ValueError(f"Unknown export format: {fmt}")
            target = path_map[fmt]
            if fmt == "graphml":
                export_graphml(target, settings)
            elif fmt == "jsonld":
                export_jsonld(target, settings)
            elif fmt == "turtle":
                export_turtle(target, settings)
            elif fmt == "cypher":
                export_cypher(target, settings)
            reporter.advance(1, message=f"Wrote {target.name}")
            result = {"path": str(target), "format": fmt}
        else:
            raise ValueError(f"Unknown job kind: {kind}")

        reporter.publish_data_changed(_data_resources(kind))
        if exit_code == 0:
            _finish_job(store, loop, job_id, kind, status="completed", result=result)
        else:
            _finish_job(
                store,
                loop,
                job_id,
                kind,
                status="partial",
                result=result,
                error=_error("job_partial", "Job finished with errors", "Review logs and retry."),
                message="partial",
            )
    except JobCancelled:
        _finish_job(store, loop, job_id, kind, status="cancelled", message="cancelled")
    except Exception as exc:  # noqa: BLE001
        err = _error("job_failed", str(exc)[:500], hint="See job logs for details.")
        _finish_job(store, loop, job_id, kind, status="failed", error=err, message=str(exc)[:200])
    finally:
        _cancel_tokens.pop(job_id, None)


def _data_resources(kind: str) -> list[str]:
    if kind == "sync":
        return ["runs", "changes", "stats", "sources", "vault"]
    if kind in ("graph_rebuild", "neo4j_sync", "export"):
        return ["graph", "ontology", "health"]
    if kind == "reparse":
        return ["graph", "ontology"]
    return []


async def _run_job(job_id: int) -> None:
    loop = _main_loop or asyncio.get_running_loop()
    try:
        await asyncio.to_thread(_execute_job, job_id, loop)
    except Exception as exc:  # noqa: BLE001
        store = _store()
        err = _error("worker_error", str(exc)[:500])
        _finish_job(store, loop, job_id, "unknown", status="failed", error=err)


async def _worker_loop() -> None:
    while True:
        try:
            store = _store()
            if store.running_job() is not None:
                await asyncio.sleep(0.5)
                continue
            nxt = store.next_queued_job()
            if nxt is not None:
                async with _job_lock:
                    if store.running_job() is None:
                        await _run_job(int(nxt["id"]))
        except Exception:
            logger.exception("Job worker loop error")
        await asyncio.sleep(0.5)


def start_job_worker(loop: asyncio.AbstractEventLoop) -> None:
    global _worker_task, _main_loop
    _main_loop = loop
    if _worker_task is None or _worker_task.done():
        _worker_task = loop.create_task(_worker_loop())


async def stop_job_worker() -> None:
    global _worker_task, _main_loop
    for token in list(_cancel_tokens.values()):
        token.set()
    if _worker_task is not None and not _worker_task.done():
        _worker_task.cancel()
        try:
            await _worker_task
        except asyncio.CancelledError:
            pass
    _worker_task = None
    _main_loop = None


def ensure_worker_started() -> None:
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    start_job_worker(loop)


async def enqueue_job(kind: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    kinds = JOB_KINDS()
    if kind not in kinds:
        raise ValueError(f"Invalid job kind: {kind}")
    store = _store()
    params = params or {}
    if kind == "sync":
        wanted = params.get("sources") or []
        if len(wanted) == 1:
            active = store.active_sync_job_for(str(wanted[0]))
            if active:
                from apiripple.sync_lock import SourceBusyError

                raise SourceBusyError(str(wanted[0]), active.get("run_id"))
    job_id = store.create_job(kind, params)
    ensure_worker_started()
    await event_bus.publish(JobEvent("job_queued", job_id, {"kind": kind}))
    job = store.get_job(job_id)
    return {"status": "queued", "job": job}


async def cancel_job(job_id: int) -> dict[str, Any]:
    store = _store()
    job = store.get_job(job_id)
    if not job:
        return {"status": "not_found"}
    if job["status"] in ("completed", "failed", "cancelled", "interrupted", "partial"):
        return {"status": "already_finished", "job": job}
    store.request_job_cancel(job_id)
    token = _cancel_tokens.get(job_id)
    if token is not None:
        token.set()
    if job.get("run_id"):
        store.request_run_cancel(int(job["run_id"]))
    await event_bus.publish(JobEvent("job_cancel_requested", job_id, {}))
    return {"status": "ok"}
