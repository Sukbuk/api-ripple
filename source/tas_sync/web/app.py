from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import yaml
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from tas_sync.config import Settings, enabled_sources, get_settings, load_sources
from tas_sync.ontology.export import export_cypher, export_graphml, export_jsonld, export_turtle
from tas_sync.ontology.project import rebuild_graph
from tas_sync.ontology.schema import ontology_export
from tas_sync.run import run_sync
from tas_sync.store.db import Store
from tas_sync.web.scheduler import ScheduleState, apply_schedule, get_schedule_state, init_scheduler

app = FastAPI(title="tas-sync dashboard")
_static = Path(__file__).resolve().parent / "static"
_run_task: asyncio.Task[None] | None = None


class SchedulePayload(BaseModel):
    mode: str = "interval"
    interval_minutes: int = Field(default=10080, ge=1)
    cron: str = "0 3 * * 1"
    enabled: bool = False


class ConfigPayload(BaseModel):
    max_concurrency: int | None = None
    requests_per_second: float | None = None
    success_threshold: float | None = None
    sources: dict[str, bool] | None = None


@app.on_event("startup")
def _startup() -> None:
    settings = get_settings()
    Store(settings.db_path()).init_schema()
    init_scheduler()


@app.get("/api/ontology")
def api_ontology() -> dict[str, Any]:
    return ontology_export()


@app.get("/api/graph")
def api_graph(
    api: str | None = None,
    type: str | None = None,
    limit: int = 500,
) -> dict[str, Any]:
    settings = get_settings()
    store = Store(settings.db_path())
    types = [type] if type else None
    return store.query_graph(entity_types=types, api=api, limit=limit)


@app.get("/api/entity/{entity_id}")
def api_entity(entity_id: str) -> dict[str, Any]:
    settings = get_settings()
    store = Store(settings.db_path())
    entity = store.get_entity(entity_id)
    if not entity:
        raise HTTPException(status_code=404, detail="Entity not found")
    entity["neighbors"] = store.entity_neighbors(entity_id)
    return entity


@app.get("/api/search")
def api_search(q: str, limit: int = 30) -> list[dict[str, Any]]:
    settings = get_settings()
    store = Store(settings.db_path())
    return store.search_entities(q, limit=limit)


@app.get("/api/config")
def api_get_config() -> dict[str, Any]:
    settings = get_settings()
    sf = load_sources(settings)
    return {
        "settings": {
            "max_concurrency": settings.max_concurrency,
            "requests_per_second": settings.requests_per_second,
            "success_threshold": settings.success_threshold,
            "data_dir": str(settings.resolved_data_dir()),
            "vault_dir": str(settings.resolved_vault_dir()),
        },
        "sources": [{"id": s.id, "title": s.title, "enabled": s.enabled} for s in sf.sources],
    }


@app.put("/api/config")
def api_put_config(payload: ConfigPayload) -> dict[str, str]:
    settings = get_settings()
    if payload.max_concurrency is not None:
        settings.max_concurrency = payload.max_concurrency
    if payload.requests_per_second is not None:
        settings.requests_per_second = payload.requests_per_second
    if payload.success_threshold is not None:
        settings.success_threshold = payload.success_threshold
    if payload.sources:
        path = settings.resolved_config_dir() / "sources.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        for src in data.get("sources", []):
            if src["id"] in payload.sources:
                src["enabled"] = bool(payload.sources[src["id"]])
        path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return {"status": "ok"}


@app.get("/api/schedule")
def api_get_schedule() -> dict[str, Any]:
    state = get_schedule_state()
    next_run = None
    sched = init_scheduler()
    job = sched.get_job("tas-sync-run")
    if job and job.next_run_time:
        next_run = job.next_run_time.isoformat()
    return {
        "mode": state.mode,
        "interval_minutes": state.interval_minutes,
        "cron": state.cron,
        "enabled": state.enabled,
        "next_run_time": next_run,
    }


@app.put("/api/schedule")
def api_put_schedule(payload: SchedulePayload) -> dict[str, Any]:
    state = ScheduleState(
        mode=payload.mode,
        interval_minutes=payload.interval_minutes,
        cron=payload.cron,
        enabled=payload.enabled,
    )
    return apply_schedule(state)


@app.get("/api/runs")
def api_runs(limit: int = 50) -> list[dict[str, Any]]:
    settings = get_settings()
    return Store(settings.db_path()).list_runs(limit)


@app.post("/api/runs")
async def api_trigger_run() -> dict[str, Any]:
    global _run_task
    if _run_task and not _run_task.done():
        return {"status": "already_running"}

    async def _runner() -> None:
        await run_sync()

    _run_task = asyncio.create_task(_runner())
    return {"status": "started"}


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


@app.get("/api/changes")
def api_changes(limit: int = 100) -> list[dict[str, Any]]:
    settings = get_settings()
    with Store(settings.db_path()).connect() as conn:
        rows = conn.execute(
            """
            SELECT c.*, p.display_name, p.portal_url
            FROM changes c
            LEFT JOIN pages p ON p.page_key = c.page_key
            ORDER BY c.id DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
    out = []
    for row in rows:
        item = dict(row)
        item["detail"] = json.loads(item.pop("detail_json"))
        out.append(item)
    return out


@app.post("/api/graph/rebuild")
def api_graph_rebuild() -> dict[str, str]:
    rebuild_graph()
    return {"status": "ok"}


@app.get("/api/export/{fmt}")
def api_export(fmt: str) -> FileResponse:
    settings = get_settings()
    out = settings.resolved_data_dir() / "exports"
    paths = {
        "graphml": out / "graph.graphml",
        "jsonld": out / "graph.jsonld",
        "turtle": out / "graph.ttl",
        "cypher": out / "graph.cypher",
    }
    if fmt not in paths:
        raise HTTPException(status_code=404)
    if fmt == "graphml":
        export_graphml(paths[fmt], settings)
    elif fmt == "jsonld":
        export_jsonld(paths[fmt], settings)
    elif fmt == "turtle":
        export_turtle(paths[fmt], settings)
    else:
        export_cypher(paths[fmt], settings)
    return FileResponse(paths[fmt])


@app.get("/api/dashboard")
def api_dashboard() -> dict[str, Any]:
    settings = get_settings()
    store = Store(settings.db_path())
    with store.connect() as conn:
        pages = conn.execute("SELECT COUNT(*) AS n FROM pages").fetchone()["n"]
        entities = conn.execute("SELECT COUNT(*) AS n FROM entities").fetchone()["n"]
        edges = conn.execute("SELECT COUNT(*) AS n FROM edges").fetchone()["n"]
        by_api = conn.execute(
            "SELECT source_id, COUNT(*) AS n FROM pages GROUP BY source_id ORDER BY n DESC"
        ).fetchall()
    return {
        "pages": pages,
        "entities": entities,
        "edges": edges,
        "enabled_sources": len(enabled_sources(settings)),
        "by_api": [dict(r) for r in by_api],
        "runs": store.list_runs(10),
    }


@app.get("/favicon.ico")
def favicon() -> Response:
    return Response(status_code=204)


if _static.exists():
    app.mount("/assets", StaticFiles(directory=_static / "assets"), name="assets")

    @app.get("/")
    def spa_index() -> FileResponse:
        return FileResponse(_static / "index.html")
