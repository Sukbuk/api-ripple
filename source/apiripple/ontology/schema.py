from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

ONTOLOGY_VERSION = 3  # 3: RDF namespace moved to urn:apiripple (BR-11)


@dataclass(frozen=True)
class NodeType:
    key: tuple[str, ...]
    props: dict[str, type] = field(default_factory=dict)
    label_prop: str = "label"
    description: str = ""
    category: str = "General"
    color: str = "#8b949e"
    icon: str = "circle"
    caption_prop: str = "label"
    lod: int = 1
    searchable: bool = True


@dataclass(frozen=True)
class EdgeType:
    src: str
    dst: str
    props: dict[str, type] = field(default_factory=dict)
    description: str = ""


NODE_TYPES: dict[str, NodeType] = {
    "Api": NodeType(
        key=("source_id",),
        label_prop="title",
        description="APS API product (TOC source)",
        category="API",
        color="#4e9eff",
        lod=0,
    ),
    "Resource": NodeType(
        key=("api", "path_prefix"),
        label_prop="label",
        description="Logical resource grouping for endpoints",
        category="API",
        color="#58a6ff",
        lod=0,
    ),
    "Endpoint": NodeType(
        key=("api", "method", "path"),
        label_prop="label",
        description="HTTP operation",
        category="API",
        color="#7ee787",
        lod=1,
    ),
    "Parameter": NodeType(
        key=("endpoint_id", "location", "path"),
        label_prop="path",
        description="Request or response field",
        category="API",
        color="#a5d6ff",
        lod=2,
        searchable=False,
    ),
    "ResponseBody": NodeType(
        key=("endpoint_id", "status"),
        label_prop="status",
        description="Response body for a status code",
        category="API",
        color="#79c0ff",
        lod=2,
    ),
    "Schema": NodeType(
        key=("name",),
        label_prop="name",
        description="Named schema / type reference",
        category="API",
        color="#d2a8ff",
        lod=2,
    ),
    "Scope": NodeType(
        key=("value",),
        label_prop="value",
        description="OAuth scope",
        category="Security",
        color="#f778ba",
        lod=0,
    ),
    "AuthContext": NodeType(
        key=("value",),
        label_prop="value",
        description="Authentication context",
        category="Security",
        color="#ff7b72",
        lod=0,
    ),
    "StatusCode": NodeType(
        key=("code",),
        label_prop="code",
        description="HTTP status code",
        category="API",
        color="#ffa657",
        lod=1,
    ),
    "Guide": NodeType(
        key=("page_key",),
        label_prop="title",
        description="Documentation page",
        category="Docs",
        color="#d2a8ff",
        lod=1,
    ),
    "Changelog": NodeType(
        key=("page_key",),
        label_prop="title",
        description="Changelog page",
        category="Docs",
        color="#e3b341",
        lod=1,
    ),
    "SdkPackage": NodeType(
        key=("source_id",),
        label_prop="title",
        description="SDK documentation package",
        category="SDK",
        color="#3fb950",
        lod=0,
    ),
    "SdkNamespace": NodeType(
        key=("fqn",),
        label_prop="fqn",
        description="SDK namespace",
        category="SDK",
        color="#56d364",
        lod=1,
    ),
    "SdkClass": NodeType(
        key=("page_key",),
        label_prop="name",
        description="SDK class or enum page",
        category="SDK",
        color="#7ee787",
        lod=1,
    ),
    "SdkMember": NodeType(
        key=("page_key", "name", "member_type"),
        label_prop="name",
        description="Method, property, or field",
        category="SDK",
        color="#aff5b4",
        lod=2,
    ),
    "Release": NodeType(
        key=("repo", "tag"),
        label_prop="tag",
        description="GitHub SDK release",
        category="SDK",
        color="#8b949e",
        lod=2,
    ),
    "SyncRun": NodeType(
        key=("run_id",),
        label_prop="label",
        description="APIRipple pipeline run",
        category="Meta",
        color="#6e7681",
        lod=2,
        searchable=False,
    ),
    "ExternalRef": NodeType(
        key=("href",),
        label_prop="href",
        description="Unresolved external link",
        category="Meta",
        color="#8b949e",
        lod=2,
    ),
}

EDGE_TYPES: dict[str, EdgeType] = {
    "DEFINES": EdgeType(src="Api", dst="Endpoint", description="API defines endpoint"),
    "IN_GROUP": EdgeType(src="Api", dst="Guide", description="Page belongs to API"),
    "HAS_RESOURCE": EdgeType(src="Api", dst="Resource"),
    "HAS_ENDPOINT": EdgeType(src="Resource", dst="Endpoint"),
    "HAS_PARAMETER": EdgeType(src="Endpoint", dst="Parameter"),
    "HAS_FIELD": EdgeType(src="Parameter", dst="Parameter"),
    "HAS_TYPE": EdgeType(src="Parameter", dst="Schema"),
    "RETURNS_BODY": EdgeType(src="Endpoint", dst="ResponseBody"),
    "REQUIRES_SCOPE": EdgeType(src="Endpoint", dst="Scope"),
    "USES_AUTH": EdgeType(src="Endpoint", dst="AuthContext"),
    "RETURNS_STATUS": EdgeType(src="Endpoint", dst="StatusCode"),
    "REFERENCES": EdgeType(src="*", dst="*"),
    "SEE_ALSO": EdgeType(src="*", dst="*"),
    "CONTAINS": EdgeType(src="SdkPackage", dst="SdkNamespace"),
    "DECLARES": EdgeType(src="SdkNamespace", dst="SdkClass"),
    "HAS_MEMBER": EdgeType(src="SdkClass", dst="SdkMember"),
    "HAS_RELEASE": EdgeType(src="SdkPackage", dst="Release"),
    "WRAPS": EdgeType(src="Endpoint", dst="Schema"),
    "DEPRECATES": EdgeType(src="*", dst="*"),
    "CHANGED_IN": EdgeType(src="*", dst="SyncRun"),
}


def ontology_export() -> dict[str, Any]:
    return {
        "version": ONTOLOGY_VERSION,
        "node_types": {
            name: {
                "key": list(nt.key),
                "label_prop": nt.label_prop,
                "props": list(nt.props),
                "description": nt.description,
                "category": nt.category,
                "color": nt.color,
                "icon": nt.icon,
                "caption_prop": nt.caption_prop,
                "lod": nt.lod,
                "searchable": nt.searchable,
            }
            for name, nt in NODE_TYPES.items()
        },
        "edge_types": {
            name: {
                "src": et.src,
                "dst": et.dst,
                "props": list(et.props),
                "description": et.description,
            }
            for name, et in EDGE_TYPES.items()
        },
    }
