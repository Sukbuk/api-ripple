from __future__ import annotations

import re
from typing import Any

import networkx as nx
from rich.console import Console

from apiripple.config import Settings, get_settings
from apiripple.ontology.schema import ONTOLOGY_VERSION
from apiripple.parse.models import PageDocument, PageKind, Parameter
from apiripple.store.db import Store, edge_id, entity_id

console = Console()

_PRIMITIVE_TYPES = frozenset(
    {"string", "integer", "int", "number", "boolean", "bool", "object", "array", "null", ""}
)


def _norm_portal_path(href: str) -> str:
    path = href.split("#")[0].split("?")[0]
    if path.startswith("http://") or path.startswith("https://"):
        path = re.sub(r"^https?://aps\.autodesk\.com", "", path)
    return path.rstrip("/").lower()


def _resolve_page_key(href: str, index: dict[str, str]) -> str | None:
    key = _norm_portal_path(href)
    if key in index:
        return index[key]
    parts = key.split("/")
    while len(parts) > 3:
        parts.pop()
        candidate = "/".join(parts)
        if candidate in index:
            return index[candidate]
    return None


def _page_entity_type(doc: PageDocument) -> str:
    if doc.kind == PageKind.CHANGELOG:
        return "Changelog"
    if doc.kind == PageKind.HTTP_REFERENCE and doc.endpoint and doc.endpoint.method:
        return "Endpoint"
    if doc.kind in (PageKind.SDK_CLASS, PageKind.SDK_ENUM, PageKind.SDK_NAMESPACE):
        return "SdkClass"
    return "Guide"


def _resource_prefix(path: str) -> str:
    clean = path.split("?")[0]
    parts = [p for p in clean.split("/") if p and not p.startswith(":")]
    if len(parts) <= 2:
        return "/" + "/".join(parts) if parts else "/"
    return "/" + "/".join(parts[:3])


def _maybe_schema(param_type: str) -> str | None:
    t = (param_type or "").strip()
    if not t or t.lower() in _PRIMITIVE_TYPES:
        return None
    return t


class GraphBuilder:
    def __init__(self, index: dict[str, str], sdk_member_limit: int = 500) -> None:
        self.index = index
        self.sdk_member_limit = sdk_member_limit
        self.entities: dict[str, tuple[str, str, str | None, dict[str, Any]]] = {}
        self.edges: dict[str, tuple[str, str, str, str | None, dict[str, Any]]] = {}
        self.page_entities: dict[str, str] = {}
        self.pending_crossrefs: list[tuple[str, str, str, str, str]] = []

    def add_entity(
        self,
        eid: str,
        entity_type: str,
        label: str,
        page_key: str | None,
        props: dict[str, Any],
    ) -> None:
        self.entities[eid] = (entity_type, label, page_key, props)

    def add_edge(
        self,
        eid: str,
        edge_type: str,
        src_id: str,
        dst_id: str,
        page_key: str | None,
        props: dict[str, Any],
    ) -> None:
        self.edges[eid] = (edge_type, src_id, dst_id, page_key, props)

    def _register_page(self, pk: str, doc: PageDocument) -> str:
        page_type = _page_entity_type(doc)
        if page_type == "Endpoint" and doc.endpoint:
            path = doc.endpoint.resource_url or doc.url_path
            page_eid = entity_id(
                "Endpoint",
                {"api": doc.source_id, "method": doc.endpoint.method, "path": path},
            )
            label = f"{doc.endpoint.method} {path}"
            props = {
                "method": doc.endpoint.method,
                "path": path,
                "auth_context": doc.endpoint.auth_context,
                "data_format": doc.endpoint.data_format,
                "portal_url": doc.portal_url,
                "title": doc.display_name,
                "source_id": doc.source_id,
                "kind": doc.kind.value,
            }
        elif page_type == "SdkClass":
            page_eid = entity_id("SdkClass", {"page_key": pk})
            label = doc.display_name
            props = {
                "name": doc.display_name,
                "title": doc.display_name,
                "source_id": doc.source_id,
                "portal_url": doc.portal_url,
                "kind": doc.kind.value,
            }
        elif page_type == "Changelog":
            page_eid = entity_id("Changelog", {"page_key": pk})
            label = doc.display_name
            props = {"title": doc.display_name, "portal_url": doc.portal_url}
        else:
            page_eid = entity_id("Guide", {"page_key": pk})
            label = doc.display_name
            props = {
                "title": doc.display_name,
                "api": doc.api_name,
                "source_id": doc.source_id,
                "portal_url": doc.portal_url,
                "kind": doc.kind.value,
            }
        self.add_entity(page_eid, page_type, label, pk, props)
        self.page_entities[pk] = page_eid
        return page_eid

    def _project_parameters(
        self,
        parent_eid: str,
        pk: str,
        params: list[Parameter],
        location: str,
        link_type: str = "HAS_PARAMETER",
    ) -> None:
        by_path: dict[str, str] = {}
        for param in params:
            path = param.parent_path or param.name
            if param.parent_path:
                path = f"{param.parent_path}.{param.name}" if param.parent_path else param.name
            else:
                path = param.name
            p_eid = entity_id(
                "Parameter",
                {"endpoint_id": parent_eid, "location": location, "path": path},
            )
            self.add_entity(
                p_eid,
                "Parameter",
                path,
                pk,
                {
                    "path": path,
                    "location": location,
                    "param_type": param.param_type,
                    "required": param.required,
                    "description": param.description,
                },
            )
            self.add_edge(
                edge_id(link_type, parent_eid, p_eid, {"location": location}),
                link_type,
                parent_eid,
                p_eid,
                pk,
                {"location": location},
            )
            schema_name = _maybe_schema(param.param_type)
            if schema_name:
                s_eid = entity_id("Schema", {"name": schema_name})
                self.add_entity(s_eid, "Schema", schema_name, None, {"name": schema_name})
                self.add_edge(
                    edge_id("HAS_TYPE", p_eid, s_eid, {}),
                    "HAS_TYPE",
                    p_eid,
                    s_eid,
                    pk,
                    {},
                )
            if param.parent_path and param.parent_path in by_path:
                field_parent_eid = by_path[param.parent_path]
                self.add_edge(
                    edge_id("HAS_FIELD", field_parent_eid, p_eid, {}),
                    "HAS_FIELD",
                    field_parent_eid,
                    p_eid,
                    pk,
                    {},
                )
            by_path[path] = p_eid

    def project_document(self, page_key: str, doc: PageDocument) -> None:
        page_eid = self._register_page(page_key, doc)

        api_eid = entity_id("Api", {"source_id": doc.source_id})
        self.add_entity(
            api_eid,
            "Api",
            doc.api_title or doc.api_name,
            None,
            {"source_id": doc.source_id, "title": doc.api_title},
        )
        self.add_edge(
            edge_id("IN_GROUP", api_eid, page_eid, {}),
            "IN_GROUP",
            api_eid,
            page_eid,
            page_key,
            {},
        )

        if doc.kind in (
            PageKind.SDK_CLASS,
            PageKind.SDK_ENUM,
            PageKind.SDK_NAMESPACE,
        ):
            pkg_eid = entity_id("SdkPackage", {"source_id": doc.source_id})
            self.add_entity(
                pkg_eid,
                "SdkPackage",
                doc.api_title or doc.api_name,
                None,
                {"source_id": doc.source_id, "title": doc.api_title},
            )
            fqn = doc.sdk_namespace or doc.api_name or doc.source_id
            ns_eid = entity_id("SdkNamespace", {"fqn": fqn})
            self.add_entity(ns_eid, "SdkNamespace", fqn, None, {"fqn": fqn})
            self.add_edge(
                edge_id("CONTAINS", pkg_eid, ns_eid, {}), "CONTAINS", pkg_eid, ns_eid, page_key, {}
            )
            self.add_edge(
                edge_id("DECLARES", ns_eid, page_eid, {}),
                "DECLARES",
                ns_eid,
                page_eid,
                page_key,
                {},
            )
            for member in doc.sdk_members[: self.sdk_member_limit]:
                m_eid = entity_id(
                    "SdkMember",
                    {"page_key": page_key, "name": member.name, "member_type": member.member_type},
                )
                self.add_entity(
                    m_eid,
                    "SdkMember",
                    member.name,
                    page_key,
                    {
                        "name": member.name,
                        "member_type": member.member_type,
                        "description": member.description,
                    },
                )
                self.add_edge(
                    edge_id("HAS_MEMBER", page_eid, m_eid, {}),
                    "HAS_MEMBER",
                    page_eid,
                    m_eid,
                    page_key,
                    {},
                )

        endpoint = doc.endpoint
        if endpoint and endpoint.method and doc.kind == PageKind.HTTP_REFERENCE:
            path = endpoint.resource_url or doc.url_path
            ep_eid = page_eid
            prefix = _resource_prefix(path)
            res_eid = entity_id("Resource", {"api": doc.source_id, "path_prefix": prefix})
            self.add_entity(
                res_eid,
                "Resource",
                prefix,
                None,
                {"api": doc.source_id, "path_prefix": prefix, "label": prefix},
            )
            self.add_edge(
                edge_id("HAS_RESOURCE", api_eid, res_eid, {}),
                "HAS_RESOURCE",
                api_eid,
                res_eid,
                page_key,
                {},
            )
            self.add_edge(
                edge_id("HAS_ENDPOINT", res_eid, ep_eid, {}),
                "HAS_ENDPOINT",
                res_eid,
                ep_eid,
                page_key,
                {},
            )
            self.add_edge(
                edge_id("DEFINES", api_eid, ep_eid, {}),
                "DEFINES",
                api_eid,
                ep_eid,
                page_key,
                {},
            )

            if endpoint.auth_context:
                auth_eid = entity_id("AuthContext", {"value": endpoint.auth_context})
                self.add_entity(
                    auth_eid,
                    "AuthContext",
                    endpoint.auth_context,
                    None,
                    {"value": endpoint.auth_context},
                )
                self.add_edge(
                    edge_id("USES_AUTH", ep_eid, auth_eid, {}),
                    "USES_AUTH",
                    ep_eid,
                    auth_eid,
                    page_key,
                    {},
                )

            for scope in endpoint.scopes:
                scope_eid = entity_id("Scope", {"value": scope})
                self.add_entity(scope_eid, "Scope", scope, None, {"value": scope})
                self.add_edge(
                    edge_id("REQUIRES_SCOPE", ep_eid, scope_eid, {}),
                    "REQUIRES_SCOPE",
                    ep_eid,
                    scope_eid,
                    page_key,
                    {},
                )

            for status in endpoint.status_codes:
                sc_eid = entity_id("StatusCode", {"code": status.code})
                self.add_entity(
                    sc_eid,
                    "StatusCode",
                    status.code,
                    None,
                    {"code": status.code, "description": status.description},
                )
                self.add_edge(
                    edge_id("RETURNS_STATUS", ep_eid, sc_eid, {}),
                    "RETURNS_STATUS",
                    ep_eid,
                    sc_eid,
                    page_key,
                    {},
                )

            self._project_parameters(ep_eid, page_key, endpoint.headers, "header")
            self._project_parameters(ep_eid, page_key, endpoint.uri_parameters, "path")
            self._project_parameters(ep_eid, page_key, endpoint.body_parameters, "body")

            for body in endpoint.response_bodies:
                rb_eid = entity_id(
                    "ResponseBody",
                    {"endpoint_id": ep_eid, "status": body.status_code or "default"},
                )
                self.add_entity(
                    rb_eid,
                    "ResponseBody",
                    body.status_code or "response",
                    page_key,
                    {"status": body.status_code},
                )
                self.add_edge(
                    edge_id("RETURNS_BODY", ep_eid, rb_eid, {"status": body.status_code}),
                    "RETURNS_BODY",
                    ep_eid,
                    rb_eid,
                    page_key,
                    {"status": body.status_code},
                )
                self._project_parameters(
                    rb_eid, page_key, body.parameters, "response", link_type="HAS_FIELD"
                )

        for ref in doc.cross_refs:
            if ref.context not in ("see_also", "where_used", "body", "external"):
                continue
            edge_type = "SEE_ALSO" if ref.context == "see_also" else "REFERENCES"
            self.pending_crossrefs.append((page_key, page_eid, ref.href, ref.text, edge_type))

    def resolve_crossrefs(self) -> None:
        for page_key, page_eid, href, text, edge_type in self.pending_crossrefs:
            if not href.startswith("/en/docs/"):
                if not href.startswith("http"):
                    continue
                dst = entity_id("ExternalRef", {"href": href})
                self.add_entity(dst, "ExternalRef", text or href, None, {"href": href})
            else:
                target_key = _resolve_page_key(href, self.index)
                if target_key and target_key in self.page_entities:
                    dst = self.page_entities[target_key]
                elif target_key:
                    dst = entity_id("Guide", {"page_key": target_key})
                    self.add_entity(dst, "Guide", text or href, target_key, {"href": href})
                    self.page_entities[target_key] = dst
                else:
                    dst = entity_id("ExternalRef", {"href": href})
                    self.add_entity(dst, "ExternalRef", text or href, None, {"href": href})
            self.add_edge(
                edge_id(edge_type, page_eid, dst, {"context": edge_type}),
                edge_type,
                page_eid,
                dst,
                page_key,
                {"text": text},
            )


def _wire_change_edges(builder: GraphBuilder, store: Store) -> None:
    with store.connect() as conn:
        rows = conn.execute(
            """
            SELECT c.page_key, c.run_id, c.change_type
            FROM changes c
            ORDER BY c.id DESC LIMIT 2000
            """
        ).fetchall()
    for row in rows:
        pk = row["page_key"]
        page_eid = builder.page_entities.get(pk) or entity_id("Guide", {"page_key": pk})
        run_eid = entity_id("SyncRun", {"run_id": row["run_id"]})
        builder.add_entity(
            run_eid,
            "SyncRun",
            f"run-{row['run_id']}",
            None,
            {"run_id": row["run_id"], "label": f"run-{row['run_id']}"},
        )
        builder.add_edge(
            edge_id("CHANGED_IN", page_eid, run_eid, {"change_type": row["change_type"]}),
            "CHANGED_IN",
            page_eid,
            run_eid,
            pk,
            {"change_type": row["change_type"], "run_id": row["run_id"]},
        )


def _apply_graph_metrics(builder: GraphBuilder) -> None:
    g = nx.DiGraph()
    for eid, (_etype, _label, _pk, _props) in builder.entities.items():
        g.add_node(eid)
    for _eid, (_etype, src, dst, _pk, _props) in builder.edges.items():
        if src in builder.entities and dst in builder.entities:
            g.add_edge(src, dst)
    ranks: dict[str, float] = {}
    if g.number_of_nodes():
        try:
            ranks = nx.pagerank(g, max_iter=50)
        except (nx.PowerIterationFailedConvergence, ImportError, ModuleNotFoundError):
            ranks = {}
    for eid, (etype, label, pk, props) in list(builder.entities.items()):
        props = dict(props)
        props["degree"] = int(g.degree(eid)) if eid in g else 0
        props["pagerank"] = float(ranks.get(eid, 0.0))
        builder.entities[eid] = (etype, label, pk, props)


def rebuild_graph(
    settings: Settings | None = None,
    *,
    reporter: Any | None = None,
    push_neo4j: bool | None = None,
) -> int:
    settings = settings or get_settings()
    store = Store(settings.db_path())
    store.init_schema()
    documents = store.list_current_documents()
    total = len(documents)
    if reporter:
        reporter.phase(
            "project", index=0, count=5, label="Projecting pages", total=total, unit="pages"
        )
    index = store.portal_path_index()
    builder = GraphBuilder(index, sdk_member_limit=settings.sdk_member_limit)
    count = 0
    for pk, model in documents:
        if reporter:
            reporter.check_cancel()
        doc = PageDocument.model_validate(model)
        builder.project_document(pk, doc)
        count += 1
        if reporter:
            reporter.advance(1)
    builder.resolve_crossrefs()
    _wire_change_edges(builder, store)
    if reporter:
        reporter.phase("metrics", index=1, count=5, label="Computing PageRank", unit="step")
        reporter.check_cancel()
    _apply_graph_metrics(builder)

    entity_rows = [
        (eid, etype, label, pk, props)
        for eid, (etype, label, pk, props) in builder.entities.items()
    ]
    edge_rows = [
        (eid, etype, src, dst, pk, props)
        for eid, (etype, src, dst, pk, props) in builder.edges.items()
    ]
    if reporter:
        reporter.phase("load", index=2, count=5, label="Loading graph", unit="step")
        reporter.check_cancel()
    store.replace_graph(entity_rows, edge_rows)
    if reporter:
        reporter.phase("index", index=3, count=5, label="Search index ready", unit="step")
        reporter.advance(1)
    store.set_app_state("ontology_version", ONTOLOGY_VERSION)
    do_neo4j = push_neo4j if push_neo4j is not None else settings.neo4j_auto_sync
    if do_neo4j:
        if reporter:
            reporter.phase("neo4j", index=4, count=5, label="Neo4j sync", unit="step")
        if not settings.neo4j_password:
            if reporter:
                reporter.log("warning", "Neo4j password not set; skipping push")
                reporter.advance(1, message="Neo4j skipped")
        else:
            from apiripple.graph.neo4j_store import push_to_neo4j

            if reporter:
                push_to_neo4j(settings, reporter=reporter)
            else:
                push_to_neo4j(settings)
    console.print(
        f"Graph rebuilt from {count} documents "
        f"({len(entity_rows)} entities, {len(edge_rows)} edges)"
    )
    return 0
