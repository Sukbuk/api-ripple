from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class NodeType:
    key: tuple[str, ...]
    props: dict[str, type] = field(default_factory=dict)
    label_prop: str = "label"


@dataclass(frozen=True)
class EdgeType:
    src: str
    dst: str
    props: dict[str, type] = field(default_factory=dict)


NODE_TYPES: dict[str, NodeType] = {
    "Api": NodeType(key=("source_id",), label_prop="title"),
    "Resource": NodeType(key=("api", "path"), label_prop="label"),
    "Endpoint": NodeType(key=("api", "method", "path"), label_prop="label"),
    "Parameter": NodeType(key=("endpoint_id", "path"), label_prop="path"),
    "Schema": NodeType(key=("name",), label_prop="name"),
    "Scope": NodeType(key=("value",), label_prop="value"),
    "StatusCode": NodeType(key=("code",), label_prop="code"),
    "Guide": NodeType(key=("page_key",), label_prop="title"),
    "Changelog": NodeType(key=("page_key",), label_prop="title"),
    "SdkPackage": NodeType(key=("source_id",), label_prop="title"),
    "SdkNamespace": NodeType(key=("fqn",), label_prop="fqn"),
    "SdkClass": NodeType(key=("page_key",), label_prop="name"),
    "SdkMember": NodeType(key=("page_key", "name", "member_type"), label_prop="name"),
    "Release": NodeType(key=("repo", "tag"), label_prop="tag"),
    "ExternalRef": NodeType(key=("href",), label_prop="href"),
}

EDGE_TYPES: dict[str, EdgeType] = {
    "DEFINES": EdgeType(src="Api", dst="Endpoint"),
    "IN_GROUP": EdgeType(src="Api", dst="Resource"),
    "HAS_PARAMETER": EdgeType(src="Endpoint", dst="Parameter"),
    "HAS_TYPE": EdgeType(src="Parameter", dst="Schema"),
    "REQUIRES_SCOPE": EdgeType(src="Endpoint", dst="Scope"),
    "RETURNS_STATUS": EdgeType(src="Endpoint", dst="StatusCode"),
    "REFERENCES": EdgeType(src="*", dst="*"),
    "SEE_ALSO": EdgeType(src="*", dst="*"),
    "DECLARES": EdgeType(src="SdkNamespace", dst="SdkClass"),
    "WRAPS": EdgeType(src="Endpoint", dst="Schema"),
    "DEPRECATES": EdgeType(src="*", dst="*"),
    "CHANGED_IN": EdgeType(src="*", dst="*"),
}


def ontology_export() -> dict[str, Any]:
    return {
        "node_types": {
            name: {"key": list(nt.key), "label_prop": nt.label_prop, "props": list(nt.props)}
            for name, nt in NODE_TYPES.items()
        },
        "edge_types": {
            name: {"src": et.src, "dst": et.dst, "props": list(et.props)}
            for name, et in EDGE_TYPES.items()
        },
    }
