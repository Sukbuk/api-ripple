from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response

from apiripple import workspace_migrate
from apiripple.ai.providers.factory import ai_status_payload
from apiripple.config import enabled_sources, get_settings
from apiripple.features import (
    ai_enabled,
    cms_push_enabled,
    coaching_enabled,
    discovery_enabled,
    experimental_enabled,
    graph_enabled,
    neo4j_enabled,
)
from apiripple.ontology.schema import ONTOLOGY_VERSION
from apiripple.store.db import Store
from apiripple.web.scheduler import (
    get_schedule_state,
    init_scheduler,
    next_run_time,
    owns_scheduler,
)

router = APIRouter(prefix="/api", tags=["system"])

_static = Path(__file__).resolve().parents[1] / "static"


@router.get("/dashboard")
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
    stored_version = store.get_app_state("ontology_version")
    return {
        "pages": pages,
        "entities": entities,
        "edges": edges,
        "enabled_sources": len(enabled_sources(settings)),
        "by_api": [dict(r) for r in by_api],
        "runs": store.list_runs(10),
        "ontology_version": ONTOLOGY_VERSION,
        "stored_ontology_version": stored_version,
        "rebuild_needed": stored_version != ONTOLOGY_VERSION,
    }


@router.get("/system/session")
def system_session(request: Request) -> dict[str, Any]:
    """Whether API auth is on and whether this browser is signed in. Never returns the token."""
    from apiripple.web.security import auth_disabled, request_is_authenticated

    if auth_disabled():
        return {"auth_disabled": True, "authenticated": True}
    return {"auth_disabled": False, "authenticated": request_is_authenticated(request)}


@router.post("/system/session")
def system_session_login(body: dict[str, Any], request: Request) -> JSONResponse:
    """Exchange the API token (printed by ``apiripple serve``) for an HttpOnly session cookie."""
    from apiripple.web.security import (
        SESSION_COOKIE,
        auth_disabled,
        session_cookie_value,
        token_matches,
    )

    if auth_disabled():
        return JSONResponse({"auth_disabled": True, "authenticated": True})
    token = body.get("token")
    if not isinstance(token, str) or not token_matches(token.strip()):
        raise HTTPException(status_code=401, detail="Invalid API token")
    response = JSONResponse({"auth_disabled": False, "authenticated": True})
    response.set_cookie(
        SESSION_COOKIE,
        session_cookie_value(),
        httponly=True,
        samesite="strict",
        path="/",
        secure=request.url.scheme == "https",
    )
    return response


@router.delete("/system/session")
def system_session_logout() -> JSONResponse:
    from apiripple.web.security import SESSION_COOKIE

    response = JSONResponse({"authenticated": False})
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
def readyz() -> dict[str, Any]:
    settings = get_settings()
    store = Store(settings.db_path())
    store.init_schema()
    db_ok = settings.db_path().is_file()
    if not db_ok:
        from fastapi import HTTPException

        raise HTTPException(status_code=503, detail="database not ready")
    return {"status": "ready", "database": True}


@router.get("/system/health")
def system_health() -> dict[str, Any]:
    settings = get_settings()
    store = Store(settings.db_path())
    sched = init_scheduler()
    schedule = get_schedule_state()
    active = store.active_job()
    from apiripple.health.summary import compute_overview_health
    from apiripple.health.sync_health import compute_sync_health
    from apiripple.pipeline.constants import PARSER_VERSION
    from apiripple.web.scheduler import scheduled_jobs

    sync_health = compute_sync_health(store, active_job=active)
    overview_health = compute_overview_health(store, scheduled_jobs(), active_job=active)
    with store.connect() as conn:
        stale_parser = conn.execute(
            "SELECT COUNT(*) AS n FROM documents WHERE parser_version != ?",
            (PARSER_VERSION,),
        ).fetchone()["n"]
    return {
        "database": {"ok": settings.db_path().is_file(), "path": str(settings.db_path())},
        "vault_dir": str(settings.resolved_vault_dir()),
        "workspace_migration_pending": workspace_migrate.pending()
        and not any((settings.data_dir, settings.config_dir, settings.vault_dir)),
        "scheduler": {
            "running": sched.running,
            "enabled": schedule.enabled,
            "next_run": next_run_time(),
            "owner": owns_scheduler(),
            "last_fired_at": schedule.last_fired_at,
        },
        "neo4j": _neo4j_health_payload(),
        "features": {
            "graph": graph_enabled(settings),
            "neo4j": neo4j_enabled(settings),
            "ai": ai_enabled(settings),
        },
        "ai": ai_status_payload(settings),
        "active_job": active,
        "sync_health": sync_health,
        "overview_health": overview_health,
        "content_format_update_pending": int(stale_parser) > 0,
        "parser_version": PARSER_VERSION,
        "log_path": str(settings.resolved_data_dir() / "logs" / "apiripple.log"),
    }


def _neo4j_health_payload() -> dict[str, Any]:
    if not neo4j_enabled():
        return {"ok": False, "disabled": True}
    from apiripple.graph.neo4j_store import neo4j_health

    return neo4j_health()


@router.get("/system/features")
def system_features() -> dict[str, Any]:
    settings = get_settings()
    return {
        "graph": graph_enabled(settings),
        "neo4j": neo4j_enabled(settings),
        "ai": ai_enabled(settings),
        "experimental": experimental_enabled(settings),
        "coaching_decks": coaching_enabled(settings),
        "discovery": discovery_enabled(settings),
        "cms_push": cms_push_enabled(settings),
    }


@router.get("/system/logs/recent")
def system_logs_recent(after_seq: int = 0, limit: int = 200) -> dict[str, Any]:
    from apiripple.logging_buffer import recent_log_lines

    lines, max_seq = recent_log_lines(after_seq=max(0, after_seq), limit=limit)
    return {"lines": lines, "max_seq": max_seq}


@router.get("/search")
def api_search(q: str, limit: int = 30) -> dict[str, Any]:
    settings = get_settings()
    store = Store(settings.db_path())
    items = store.search_all(q, limit=limit)
    return {"q": q.strip(), "items": items, "count": len(items)}


@router.get("/runs")
def api_runs(limit: int = 50) -> list[dict[str, Any]]:
    settings = get_settings()
    return Store(settings.db_path()).list_runs(limit)


@router.post("/runs")
async def api_trigger_run_legacy() -> dict[str, Any]:
    from fastapi import HTTPException

    from apiripple.web.jobs import enqueue_job, ensure_worker_started

    ensure_worker_started()
    result = await enqueue_job("sync", {})
    if result.get("status") == "busy":
        raise HTTPException(
            status_code=409,
            detail={"error": "job_active", "job": result.get("job")},
        )
    return result


@router.get("/ui-prefs/{key}")
def get_pref(key: str) -> dict[str, Any]:
    store = Store(get_settings().db_path())
    return {"key": key, "value": store.get_ui_pref(key)}


@router.put("/ui-prefs/{key}")
def put_pref(key: str, body: dict[str, Any]) -> dict[str, str]:
    store = Store(get_settings().db_path())
    store.set_ui_pref(key, body.get("value"))
    return {"status": "ok"}


@router.get("/export/{fmt}", response_model=None)
async def api_export(fmt: str):
    from fastapi import HTTPException
    from fastapi.responses import JSONResponse

    if not graph_enabled():
        raise HTTPException(status_code=404, detail="Graph plugin disabled")
    from apiripple.web.jobs import enqueue_job, ensure_worker_started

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
    if paths[fmt].is_file():
        return FileResponse(paths[fmt])
    ensure_worker_started()
    result = await enqueue_job("export", {"format": fmt})
    if result.get("status") == "busy":
        raise HTTPException(
            status_code=409,
            detail={"error": "job_active", "job": result.get("job")},
        )
    return JSONResponse(status_code=202, content=result)


@router.get("/favicon.ico")
def favicon() -> Response:
    return Response(status_code=204)


def mount_spa(app: Any) -> None:
    from fastapi import HTTPException
    from fastapi.responses import HTMLResponse
    from fastapi.staticfiles import StaticFiles

    if getattr(app.state, "spa_mounted", False):
        return
    app.state.spa_mounted = True

    if not _static.exists() or not (_static / "index.html").is_file():

        @app.get("/")
        def spa_missing() -> HTMLResponse:
            return HTMLResponse(
                content=(
                    "<!DOCTYPE html><html><body style='font-family:system-ui;padding:2rem'>"
                    "<h1>APIRipple dashboard</h1>"
                    "<p>The web UI bundle is not installed. Build it with:</p>"
                    "<pre>cd web &amp;&amp; npm install &amp;&amp; npm run build</pre>"
                    "<p>Or use the Docker <code>apiripple</code> service (multi-stage image builds the UI).</p>"  # noqa: E501
                    "</body></html>"
                ),
                status_code=503,
            )

        @app.get("/{full_path:path}")
        def spa_missing_catch(full_path: str) -> HTMLResponse:
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404)
            return spa_missing()

        return
    app.mount("/assets", StaticFiles(directory=_static / "assets"), name="assets")
    if (_static / "fonts").is_dir():
        app.mount("/fonts", StaticFiles(directory=_static / "fonts"), name="fonts")
    if (_static / "brand").is_dir():
        app.mount("/brand", StaticFiles(directory=_static / "brand"), name="brand")

    @app.get("/")
    def spa_index() -> FileResponse:
        return FileResponse(_static / "index.html")

    @app.get("/{full_path:path}")
    def spa_catch_all(full_path: str) -> FileResponse:
        if full_path.startswith(("api/", "assets/", "fonts/")):
            from fastapi import HTTPException

            raise HTTPException(status_code=404)
        return FileResponse(_static / "index.html")
