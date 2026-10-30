from __future__ import annotations

from typing import Any

from apiripple.ontology.schema import NODE_TYPES


def _api_id_from_props(props: dict[str, Any], entity_type: str) -> str | None:
    if entity_type == "Api":
        return props.get("source_id") if isinstance(props.get("source_id"), str) else None
    for key in ("source_id", "api"):
        val = props.get(key)
        if isinstance(val, str) and val:
            return val
    return None


def enrich_graph_payload(payload: dict[str, Any]) -> dict[str, Any]:
    nodes = payload.get("nodes") or []
    for node in nodes:
        if not isinstance(node, dict):
            continue
        etype = str(node.get("type", ""))
        meta = NODE_TYPES.get(etype)
        props = node.get("props") if isinstance(node.get("props"), dict) else {}
        node["api_id"] = _api_id_from_props(props, etype)
        node["api_title"] = props.get("title") if isinstance(props.get("title"), str) else None
        node["category"] = meta.category if meta else "General"
        if "note_path" not in node:
            page_key = node.get("page_key")
            node["note_path"] = None
            if isinstance(page_key, str) and page_key.endswith(".md"):
                node["note_path"] = page_key
    return payload
