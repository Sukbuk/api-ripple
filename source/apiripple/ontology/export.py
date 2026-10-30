from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import networkx as nx

from apiripple.brand import ENTITY_NS, ONTOLOGY_NS
from apiripple.config import Settings, get_settings
from apiripple.store.db import Store


def _scalar_props(props: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in props.items():
        if value is None or isinstance(value, (str, int, float, bool)):
            out[key] = value
        elif isinstance(value, (list, dict)):
            out[key] = json.dumps(value, ensure_ascii=False)
        else:
            out[key] = str(value)
    return out


def _graphml_node_attrs(entity_type: str, label: str, props: dict[str, Any]) -> dict[str, Any]:
    safe = _scalar_props(props)
    safe.pop("label", None)
    safe.pop("id", None)
    return {"label": label, "type": entity_type, **{f"prop_{k}": v for k, v in safe.items()}}


def export_graphml(path: Path, settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    store = Store(settings.db_path())
    g = nx.DiGraph()
    with store.connect() as conn:
        for row in conn.execute("SELECT id, entity_type, label, props_json FROM entities"):
            props = json.loads(row["props_json"])
            g.add_node(row["id"], **_graphml_node_attrs(row["entity_type"], row["label"], props))
        for row in conn.execute("SELECT id, edge_type, src_id, dst_id, props_json FROM edges"):
            props = _scalar_props(json.loads(row["props_json"]))
            g.add_edge(
                row["src_id"],
                row["dst_id"],
                id=row["id"],
                type=row["edge_type"],
                **{f"prop_{k}": v for k, v in props.items()},
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    nx.write_graphml(g, path)


def export_cypher(path: Path, settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    store = Store(settings.db_path())
    lines: list[str] = []
    with store.connect() as conn:
        for row in conn.execute("SELECT id, entity_type, label, props_json FROM entities"):
            props = _scalar_props(json.loads(row["props_json"]))
            props["id"] = row["id"]
            props["label"] = row["label"]
            lines.append(
                f"MERGE (n:{row['entity_type']} {{id: {json.dumps(row['id'])}}}) "
                f"SET n += {json.dumps(props, ensure_ascii=False)};"
            )
        for row in conn.execute("SELECT edge_type, src_id, dst_id, props_json FROM edges"):
            props = _scalar_props(json.loads(row["props_json"]))
            lines.append(
                f"MATCH (a {{id: {json.dumps(row['src_id'])}}}), (b {{id: {json.dumps(row['dst_id'])}}}) "  # noqa: E501
                f"MERGE (a)-[r:{row['edge_type']}]->(b) SET r += {json.dumps(props, ensure_ascii=False)};"  # noqa: E501
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def export_jsonld(path: Path, settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    store = Store(settings.db_path())
    graph: dict[str, Any] = {"@context": {"apiripple": ONTOLOGY_NS}, "@graph": []}
    with store.connect() as conn:
        for row in conn.execute("SELECT id, entity_type, label, props_json FROM entities"):
            item = json.loads(row["props_json"])
            item["@id"] = row["id"]
            item["@type"] = f"tas:{row['entity_type']}"
            item["label"] = row["label"]
            graph["@graph"].append(item)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(graph, indent=2), encoding="utf-8")


def export_turtle(path: Path, settings: Settings | None = None) -> None:
    try:
        from rdflib import Graph, Literal, Namespace, URIRef
        from rdflib.namespace import RDF, RDFS
    except ImportError:
        path.write_text("# rdflib not installed\n", encoding="utf-8")
        return

    settings = settings or get_settings()
    store = Store(settings.db_path())
    tas = Namespace(ONTOLOGY_NS)
    g = Graph()
    g.bind("apiripple", tas)
    with store.connect() as conn:
        for row in conn.execute("SELECT id, entity_type, label FROM entities"):
            node = URIRef(f"{ENTITY_NS}{row['id']}")
            g.add((node, RDF.type, tas[row["entity_type"]]))
            g.add((node, RDFS.label, Literal(row["label"])))
        for row in conn.execute("SELECT edge_type, src_id, dst_id FROM edges"):
            src = URIRef(f"{ENTITY_NS}{row['src_id']}")
            dst = URIRef(f"{ENTITY_NS}{row['dst_id']}")
            g.add((src, tas[row["edge_type"]], dst))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(g.serialize(format="turtle"), encoding="utf-8")
