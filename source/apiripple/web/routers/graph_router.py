from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from apiripple.config import get_settings
from apiripple.graph.enrich import enrich_graph_payload
from apiripple.graph.neo4j_store import (
    expand_neighborhood,
    graph_overview,
    meta_graph,
    neighborhood,
    neo4j_health,
    run_cypher_read,
    shortest_path,
)
from apiripple.store.db import Store
from apiripple.web.jobs import enqueue_job, ensure_worker_started

router = APIRouter(prefix="/api/graph", tags=["graph"])


class ExpandPayload(BaseModel):
    ids: list[str] = Field(min_length=1)
    edge_types: list[str] | None = None
    direction: str = "both"
    limit: int = Field(default=200, ge=1, le=2000)


class CypherPayload(BaseModel):
    query: str
    limit: int = Field(default=200, ge=1, le=500)


@router.get("")
def api_graph_sqlite(
    api: str | None = None,
    type: str | None = None,
    limit: int = 500,
) -> dict[str, Any]:
    settings = get_settings()
    store = Store(settings.db_path())
    types = [type] if type else None
    return enrich_graph_payload(store.query_graph(entity_types=types, api=api, limit=limit))


@router.get("/overview")
def api_graph_overview(limit: int = 400, edge_limit: int = 1500) -> dict[str, Any]:
    health = neo4j_health()
    if not health.get("ok"):
        raise HTTPException(status_code=503, detail=health)
    return enrich_graph_payload(graph_overview(limit=limit, edge_limit=edge_limit))


@router.post("/expand")
def api_graph_expand(body: ExpandPayload) -> dict[str, Any]:
    health = neo4j_health()
    if health.get("ok"):
        return enrich_graph_payload(
            expand_neighborhood(body.ids, direction=body.direction, limit=body.limit)
        )
    settings = get_settings()
    store = Store(settings.db_path())
    return enrich_graph_payload(store.expand_graph_subgraph(body.ids, limit=body.limit))


@router.get("/neighborhood/{entity_id}")
def api_neighborhood(entity_id: str, depth: int = 1) -> dict[str, Any]:
    health = neo4j_health()
    if not health.get("ok"):
        raise HTTPException(status_code=503, detail=health)
    return neighborhood(entity_id, depth=depth)


@router.get("/path")
def api_path(from_id: str, to_id: str, max_hops: int = 6) -> dict[str, Any]:
    health = neo4j_health()
    if not health.get("ok"):
        raise HTTPException(status_code=503, detail=health)
    return shortest_path(from_id, to_id, max_hops=max_hops)


@router.post("/rebuild", status_code=201)
async def api_graph_rebuild() -> dict[str, Any]:
    ensure_worker_started()
    result = await enqueue_job("graph_rebuild", {})
    if result.get("status") == "busy":
        raise HTTPException(
            status_code=409,
            detail={"error": "job_active", "job": result.get("job")},
        )
    return result


@router.get("/entity/{entity_id}")
def api_entity(entity_id: str) -> dict[str, Any]:
    settings = get_settings()
    store = Store(settings.db_path())
    entity = store.get_entity(entity_id)
    if not entity:
        raise HTTPException(status_code=404, detail="Entity not found")
    entity["neighbors"] = store.entity_neighbors(entity_id)
    return entity


cypher_router = APIRouter(prefix="/api/cypher", tags=["cypher"])


@cypher_router.post("")
def api_cypher(body: CypherPayload) -> dict[str, Any]:
    try:
        return run_cypher_read(body.query, limit=body.limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        name = exc.__class__.__name__
        if name in ("DriverError", "ServiceUnavailable", "SessionExpired"):
            raise HTTPException(status_code=503, detail=str(exc)[:200]) from exc
        raise


ontology_router = APIRouter(prefix="/api/ontology", tags=["ontology"])


@ontology_router.get("")
def api_ontology() -> dict[str, Any]:
    from apiripple.ontology.schema import ontology_export

    return ontology_export()


@ontology_router.get("/meta-graph")
def api_meta_graph() -> dict[str, Any]:
    health = neo4j_health()
    if not health.get("ok"):
        settings = get_settings()
        store = Store(settings.db_path())
        with store.connect() as conn:
            rows = conn.execute(
                "SELECT entity_type, COUNT(*) AS n FROM entities GROUP BY entity_type"
            ).fetchall()
        nodes = [
            {
                "id": f"type:{r['entity_type']}",
                "type": "OntologyType",
                "label": r["entity_type"],
                "count": r["n"],
            }
            for r in rows
        ]
        return {"nodes": nodes, "edges": [], "source": "sqlite"}
    return {**meta_graph(), "source": "neo4j"}
