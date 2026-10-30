from __future__ import annotations

import json
import time
import uuid
from typing import Any

from apiripple.config import Settings, get_settings
from apiripple.ontology.schema import EDGE_TYPES, NODE_TYPES
from apiripple.store.db import Store

BATCH_SIZE = 500
_cached_driver: Any = None
_cached_driver_key: tuple[str, str, str] | None = None


def _driver(settings: Settings):
    from neo4j import GraphDatabase

    global _cached_driver, _cached_driver_key
    password = settings.neo4j_password or ""
    if not password:
        raise RuntimeError("Neo4j password not set (APIRIPPLE_NEO4J_PASSWORD)")
    key = (settings.neo4j_uri, settings.neo4j_user, password)
    if _cached_driver is None or _cached_driver_key != key:
        _cached_driver = GraphDatabase.driver(
            settings.neo4j_uri, auth=(settings.neo4j_user, password)
        )
        _cached_driver_key = key
    return _cached_driver


def _ensure_constraints(session: Any) -> None:
    for label in NODE_TYPES:
        safe = label.replace("`", "")
        session.run(f"CREATE CONSTRAINT IF NOT EXISTS FOR (n:`{safe}`) REQUIRE n.id IS UNIQUE")
    session.run("CREATE CONSTRAINT IF NOT EXISTS FOR (n:Entity) REQUIRE n.id IS UNIQUE")
    session.run(
        """
        CREATE FULLTEXT INDEX entityCaptionIndex IF NOT EXISTS
        FOR (n:Entity) ON EACH [n.caption, n.label]
        """
    )


def push_to_neo4j(
    settings: Settings | None = None,
    *,
    reporter: Any | None = None,
    cancel_check: Any | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    store = Store(settings.db_path())
    entity_total, edge_total = store.count_graph_rows()
    generation = str(uuid.uuid4())
    nodes_written = 0
    edges_written = 0

    def _cancelled() -> bool:
        return bool(cancel_check and cancel_check())

    if reporter:
        reporter.phase("connect", index=0, count=5, label="Connecting to Neo4j", unit="step")
    driver = _driver(settings)
    if reporter:
        reporter.advance(1)
        reporter.phase("constraints", index=1, count=5, label="Ensuring constraints", unit="step")
    with driver.session(database=settings.neo4j_database) as session:
        _ensure_constraints(session)
        if reporter:
            reporter.advance(1)
            reporter.phase(
                "nodes",
                index=2,
                count=5,
                label="Writing nodes",
                total=entity_total,
                unit="entities",
            )
        with store.connect() as conn:
            last_id = ""
            while True:
                if _cancelled() and reporter:
                    from apiripple.web.progress import JobCancelled

                    raise JobCancelled()
                rows = conn.execute(
                    """
                    SELECT id, entity_type, label, page_key, props_json
                    FROM entities WHERE id > ? ORDER BY id LIMIT ?
                    """,
                    (last_id, BATCH_SIZE),
                ).fetchall()
                if not rows:
                    break
                batch = []
                for row in rows:
                    label = row["entity_type"]
                    if label not in NODE_TYPES:
                        continue
                    props = json.loads(row["props_json"])
                    batch.append(
                        {
                            "id": row["id"],
                            "label": label,
                            "caption": row["label"],
                            "page_key": row["page_key"],
                            "props": json.dumps(props),
                            "generation": generation,
                            "pagerank": float(props.get("pagerank") or 0.0),
                            "degree": int(props.get("degree") or 0),
                        }
                    )
                if batch:
                    for entity_type in {b["label"] for b in batch}:
                        subset = [b for b in batch if b["label"] == entity_type]
                        session.execute_write(
                            lambda tx, et=entity_type, rows=subset: tx.run(
                                f"""
                                UNWIND $rows AS row
                                MERGE (n:`{et}` {{id: row.id}})
                                SET n:Entity, n.caption = row.caption, n.page_key = row.page_key,
                                    n.props = row.props, n.sync_generation = row.generation,
                                    n.pagerank = row.pagerank, n.degree = row.degree
                                """,
                                rows=rows,
                            )
                        )
                    nodes_written += len(batch)
                    if reporter:
                        reporter.advance(len(batch))
                last_id = rows[-1]["id"]

        if reporter:
            reporter.phase(
                "edges", index=3, count=5, label="Writing edges", total=edge_total, unit="edges"
            )
        with store.connect() as conn:
            last_id = ""
            while True:
                if _cancelled() and reporter:
                    from apiripple.web.progress import JobCancelled

                    raise JobCancelled()
                rows = conn.execute(
                    """
                    SELECT id, edge_type, src_id, dst_id, props_json
                    FROM edges WHERE id > ? ORDER BY id LIMIT ?
                    """,
                    (last_id, BATCH_SIZE),
                ).fetchall()
                if not rows:
                    break
                batch = []
                for row in rows:
                    et = row["edge_type"]
                    if et not in EDGE_TYPES:
                        continue
                    batch.append(
                        {
                            "id": row["id"],
                            "type": et,
                            "src": row["src_id"],
                            "dst": row["dst_id"],
                            "props": row["props_json"],
                            "generation": generation,
                        }
                    )
                if batch:
                    for et in {b["type"] for b in batch}:
                        subset = [b for b in batch if b["type"] == et]
                        session.execute_write(
                            lambda tx, edge_t=et, rows=subset: tx.run(
                                f"""
                                UNWIND $rows AS row
                                MATCH (a:Entity {{id: row.src}}), (b:Entity {{id: row.dst}})
                                MERGE (a)-[r:`{edge_t}` {{id: row.id}}]->(b)
                                SET r.props = row.props, r.sync_generation = row.generation
                                """,
                                rows=rows,
                            )
                        )
                    edges_written += len(batch)
                    if reporter:
                        reporter.advance(len(batch))
                last_id = rows[-1]["id"]

        if reporter:
            reporter.phase("prune", index=4, count=5, label="Pruning stale nodes", unit="step")
        session.execute_write(
            lambda tx: tx.run(
                "MATCH (n:Entity) WHERE n.sync_generation <> $gen DETACH DELETE n",
                gen=generation,
            )
        )
        session.execute_write(
            lambda tx: tx.run(
                "MATCH (:Entity)-[r]->(:Entity) WHERE r.sync_generation <> $gen DELETE r",
                gen=generation,
            )
        )
        if reporter:
            reporter.advance(1)
    return {
        "nodes_written": nodes_written,
        "edges_written": edges_written,
        "generation": generation,
        "at": time.time(),
    }


def neo4j_health(settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    if not settings.neo4j_password:
        return {"ok": False, "error": "password_not_configured"}
    try:
        driver = _driver(settings)
        with driver.session(database=settings.neo4j_database) as session:
            row = session.run("RETURN 1 AS n").single()
            count = session.run("MATCH (n) RETURN count(n) AS c").single()
            return {
                "ok": bool(row and row["n"] == 1),
                "nodes": int(count["c"]) if count else 0,
            }
    except Exception as exc:  # noqa: BLE001 — health probe
        return {"ok": False, "error": str(exc)[:200]}


_CYPHER_DENY = (
    "load csv",
    "call dbms",
    "call apoc",
    "apoc.",
    "dbms.",
    "create ",
    "merge ",
    "delete ",
    "detach ",
    "set ",
    "remove ",
    "drop ",
    "foreach",
)


def _reject_dangerous_cypher(query: str) -> None:
    lowered = query.strip().lower()
    for token in _CYPHER_DENY:
        if token in lowered:
            raise ValueError(f"Query not allowed: {token.strip()}")


def run_cypher_read(
    query: str,
    *,
    settings: Settings | None = None,
    limit: int = 200,
    timeout_s: float = 15.0,
) -> dict[str, Any]:
    settings = settings or get_settings()
    q = query.strip().rstrip(";")
    if not q:
        raise ValueError("Empty query")
    _reject_dangerous_cypher(q)
    cap = max(1, min(int(limit), 1000))

    def _read(tx: Any) -> list[dict[str, Any]]:
        result = tx.run(q, timeout=timeout_s)
        rows: list[dict[str, Any]] = []
        for record in result:
            if len(rows) >= cap:
                break
            rows.append(dict(record))
        return rows

    driver = _driver(settings)
    with driver.session(database=settings.neo4j_database) as session:
        records = session.execute_read(_read)
    return {"rows": records, "truncated": len(records) >= cap}


def graph_overview(
    settings: Settings | None = None,
    limit: int = 400,
    edge_limit: int = 1500,
) -> dict[str, Any]:
    settings = settings or get_settings()
    lod_types = ("Api", "Resource", "Scope", "AuthContext", "SdkPackage")
    placeholders = ", ".join(f"'{t}'" for t in lod_types)
    node_cap = max(1, min(int(limit), 2000))
    edge_cap = max(1, min(int(edge_limit), 5000))
    # Cap nodes first, then only edges whose endpoints are both in that set.
    # Without the endpoint filter, a few hundred high-degree nodes can return
    # tens of thousands of rels and freeze the NVL canvas in the dashboard.
    q = f"""
    MATCH (n)
    WHERE any(l IN labels(n) WHERE l IN [{placeholders}])
    WITH n
    ORDER BY coalesce(n.pagerank, 0) DESC, coalesce(n.caption, n.id)
    LIMIT {node_cap}
    WITH collect(n) AS ns
    UNWIND ns AS n
    OPTIONAL MATCH (n)-[r]->(m)
    WHERE m IN ns
    WITH ns, collect(DISTINCT r) AS rels
    RETURN ns AS nodes, rels[..{edge_cap}] AS rels
    """
    driver = _driver(settings)
    with driver.session(database=settings.neo4j_database) as session:
        rec = session.run(q).single()
    nodes_out = []
    edges_out = []
    if rec:
        for node in rec["nodes"] or []:
            if node is None:
                continue
            labels = list(node.labels)
            etype = next((l for l in labels if l in NODE_TYPES), labels[0] if labels else "Entity")  # noqa: E741
            nodes_out.append(
                {
                    "id": node.get("id"),
                    "type": etype,
                    "label": node.get("caption") or node.get("id"),
                    "props": json.loads(node.get("props") or "{}"),
                }
            )
        for rel in rec["rels"] or []:
            if rel is None:
                continue
            edges_out.append(
                {
                    "id": rel.get("id")
                    or f"{rel.start_node.get('id')}-{rel.type}-{rel.end_node.get('id')}",
                    "type": rel.type,
                    "source": rel.start_node.get("id"),
                    "target": rel.end_node.get("id"),
                }
            )
    return {"nodes": nodes_out, "edges": edges_out}


def expand_neighborhood(
    entity_ids: list[str],
    *,
    direction: str = "both",
    limit: int = 200,
    settings: Settings | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    rel = "-[r]-"
    if direction == "out":
        rel = "-[r]->"
    elif direction == "in":
        rel = "<-[r]-"
    q = f"""
    UNWIND $ids AS eid
    MATCH (n:Entity {{id: eid}})
    OPTIONAL MATCH (n){rel}(m)
    WITH collect(DISTINCT n) + collect(DISTINCT m) AS nodes, collect(DISTINCT r) AS rels
    RETURN nodes, rels
    LIMIT {int(limit)}
    """
    driver = _driver(settings)
    with driver.session(database=settings.neo4j_database) as session:
        rec = session.run(q, ids=entity_ids).single()
    return _pack_graph_record(rec)


def neighborhood(
    entity_id: str, depth: int = 1, settings: Settings | None = None
) -> dict[str, Any]:
    settings = settings or get_settings()
    depth = max(1, min(depth, 6))
    q = f"""
    MATCH (n:Entity {{id: $eid}})
    CALL {{
      WITH n
      MATCH path = (n)-[*1..{depth}]-(m)
      RETURN nodes(path) AS ns, relationships(path) AS rs
    }}
    RETURN collect(DISTINCT ns) AS node_lists, collect(DISTINCT rs) AS rel_lists
    """
    driver = _driver(settings)
    with driver.session(database=settings.neo4j_database) as session:
        rec = session.run(q, eid=entity_id).single()
    nodes: dict[str, dict[str, Any]] = {}
    edges: list[dict[str, Any]] = []
    if rec:
        for nlist in rec["node_lists"] or []:
            for node in nlist or []:
                nid = node.get("id")
                if nid and nid not in nodes:
                    labels = list(node.labels)
                    etype = next((l for l in labels if l in NODE_TYPES), "Entity")  # noqa: E741
                    nodes[nid] = {
                        "id": nid,
                        "type": etype,
                        "label": node.get("caption") or nid,
                    }
        for rlist in rec["rel_lists"] or []:
            for rel in rlist or []:
                edges.append(
                    {
                        "id": rel.get("id") or rel.element_id,
                        "type": rel.type,
                        "source": rel.start_node.get("id"),
                        "target": rel.end_node.get("id"),
                    }
                )
    return {"nodes": list(nodes.values()), "edges": edges}


def shortest_path(
    from_id: str,
    to_id: str,
    max_hops: int = 6,
    settings: Settings | None = None,
) -> dict[str, Any]:
    settings = settings or get_settings()
    hops = max(1, min(int(max_hops), 6))
    q = f"""
    MATCH (a:Entity {{id: $from}}), (b:Entity {{id: $to}})
    MATCH p = shortestPath((a)-[*..{hops}]-(b))
    RETURN p
    """
    driver = _driver(settings)
    with driver.session(database=settings.neo4j_database) as session:
        rec = session.run(q, **{"from": from_id, "to": to_id}).single()
    if not rec or not rec["p"]:
        return {"nodes": [], "edges": []}
    path = rec["p"]
    nodes = [
        {
            "id": n.get("id"),
            "type": next((l for l in n.labels if l in NODE_TYPES), "Entity"),  # noqa: E741
            "label": n.get("caption") or n.get("id"),
        }
        for n in path.nodes
    ]
    edges = [
        {
            "id": r.get("id") or r.element_id,
            "type": r.type,
            "source": r.start_node.get("id"),
            "target": r.end_node.get("id"),
        }
        for r in path.relationships
    ]
    return {"nodes": nodes, "edges": edges}


def meta_graph(settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    q = """
    MATCH (n)
    UNWIND labels(n) AS lbl
    WITH lbl WHERE lbl <> 'Entity'
    RETURN lbl AS type, count(*) AS count
    """
    driver = _driver(settings)
    with driver.session(database=settings.neo4j_database) as session:
        rows = list(session.run(q))
    nodes = [
        {"id": f"type:{r['type']}", "type": "OntologyType", "label": r["type"], "count": r["count"]}
        for r in rows
    ]
    edges = []
    for et, spec in EDGE_TYPES.items():
        if spec.src != "*" and spec.dst != "*":
            edges.append(
                {
                    "id": f"meta:{et}",
                    "type": et,
                    "source": f"type:{spec.src}",
                    "target": f"type:{spec.dst}",
                }
            )
    return {"nodes": nodes, "edges": edges}


def _pack_graph_record(rec: Any) -> dict[str, Any]:
    nodes_out: list[dict[str, Any]] = []
    edges_out: list[dict[str, Any]] = []
    if not rec:
        return {"nodes": nodes_out, "edges": edges_out}
    for node in rec.get("nodes") or []:
        if node is None:
            continue
        labels = list(node.labels)
        etype = next((l for l in labels if l in NODE_TYPES), "Entity")  # noqa: E741
        nodes_out.append(
            {
                "id": node.get("id"),
                "type": etype,
                "label": node.get("caption") or node.get("id"),
            }
        )
    for rel in rec.get("rels") or []:
        if rel is None:
            continue
        edges_out.append(
            {
                "id": rel.get("id") or rel.element_id,
                "type": rel.type,
                "source": rel.start_node.get("id"),
                "target": rel.end_node.get("id"),
            }
        )
    return {"nodes": nodes_out, "edges": edges_out}
