from __future__ import annotations

from fastapi import FastAPI

from apiripple.features import graph_enabled, neo4j_enabled


def register_graph_plugin(app: FastAPI) -> None:
    if getattr(app.state, "graph_plugin_registered", False):
        return
    if not graph_enabled():
        return
    app.state.graph_plugin_registered = True
    from apiripple.web.routers.graph_router import cypher_router, ontology_router
    from apiripple.web.routers.graph_router import router as graph_router

    app.include_router(graph_router)
    if neo4j_enabled():
        app.include_router(cypher_router)
    app.include_router(ontology_router)
