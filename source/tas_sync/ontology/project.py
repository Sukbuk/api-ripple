from __future__ import annotations

import re
from typing import Any

from rich.console import Console

from tas_sync.config import Settings, get_settings
from tas_sync.parse.models import PageDocument, PageKind
from tas_sync.store.db import Store, edge_id, entity_id

console = Console()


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


def _page_entity_type(kind: str) -> str:
    if kind == PageKind.CHANGELOG.value:
        return "Changelog"
    if kind in (PageKind.SDK_CLASS.value, PageKind.SDK_ENUM.value, PageKind.SDK_NAMESPACE.value):
        return "SdkClass"
    return "Guide"


class GraphBuilder:
    def __init__(self, index: dict[str, str]) -> None:
        self.index = index
        self.entities: dict[str, tuple[str, str, str | None, dict[str, Any]]] = {}
        self.edges: dict[str, tuple[str, str, str, str | None, dict[str, Any]]] = {}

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

    def project_document(self, page_key: str, doc: PageDocument) -> None:
        page_type = _page_entity_type(doc.kind.value)
        page_eid = entity_id(page_type, {"page_key": page_key})
        self.add_entity(
            page_eid,
            page_type,
            doc.display_name,
            page_key,
            {
                "title": doc.display_name,
                "api": doc.api_name,
                "source_id": doc.source_id,
                "portal_url": doc.portal_url,
                "kind": doc.kind.value,
            },
        )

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

        endpoint = doc.endpoint
        if endpoint and endpoint.method and doc.kind == PageKind.HTTP_REFERENCE:
            path = endpoint.resource_url or doc.url_path
            ep_eid = entity_id(
                "Endpoint",
                {"api": doc.source_id, "method": endpoint.method, "path": path},
            )
            label = f"{endpoint.method} {path}"
            self.add_entity(
                ep_eid,
                "Endpoint",
                label,
                page_key,
                {
                    "method": endpoint.method,
                    "path": path,
                    "auth_context": endpoint.auth_context,
                    "data_format": endpoint.data_format,
                    "portal_url": doc.portal_url,
                },
            )
            self.add_edge(
                edge_id("DEFINES", api_eid, ep_eid, {}),
                "DEFINES",
                api_eid,
                ep_eid,
                page_key,
                {},
            )
            self.add_edge(
                edge_id("REFERENCES", page_eid, ep_eid, {"context": "page"}),
                "REFERENCES",
                page_eid,
                ep_eid,
                page_key,
                {"context": "page"},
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

        for member in doc.sdk_members[:50]:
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
                edge_id("DECLARES", page_eid, m_eid, {}),
                "DECLARES",
                page_eid,
                m_eid,
                page_key,
                {},
            )

        for ref in doc.cross_refs:
            if ref.context not in ("see_also", "where_used", "body"):
                continue
            edge_type = "SEE_ALSO" if ref.context == "see_also" else "REFERENCES"
            if not ref.href.startswith("/en/docs/"):
                if ref.context != "external":
                    continue
                dst = entity_id("ExternalRef", {"href": ref.href})
                self.add_entity(dst, "ExternalRef", ref.text or ref.href, None, {"href": ref.href})
            else:
                target_key = _resolve_page_key(ref.href, self.index)
                if target_key:
                    dst = entity_id("Guide", {"page_key": target_key})
                    self.add_entity(
                        dst,
                        "Guide",
                        ref.text or ref.href,
                        target_key,
                        {"href": ref.href},
                    )
                else:
                    dst = entity_id("ExternalRef", {"href": ref.href})
                    self.add_entity(dst, "ExternalRef", ref.text or ref.href, None, {"href": ref.href})
            self.add_edge(
                edge_id(edge_type, page_eid, dst, {"context": ref.context}),
                edge_type,
                page_eid,
                dst,
                page_key,
                {"context": ref.context, "text": ref.text},
            )


def _wire_change_edges(builder: GraphBuilder, store: Store) -> None:
    with store.connect() as conn:
        rows = conn.execute(
            """
            SELECT DISTINCT c.page_key, c.run_id
            FROM changes c
            ORDER BY c.id DESC LIMIT 2000
            """
        ).fetchall()
    for row in rows:
        page_key = row["page_key"]
        page_eid = entity_id("Guide", {"page_key": page_key})
        run_eid = entity_id("Release", {"repo": "tas-sync", "tag": f"run-{row['run_id']}"})
        builder.add_entity(
            run_eid,
            "Release",
            f"run-{row['run_id']}",
            None,
            {"run_id": row["run_id"]},
        )
        builder.add_edge(
            edge_id("CHANGED_IN", page_eid, run_eid, {}),
            "CHANGED_IN",
            page_eid,
            run_eid,
            page_key,
            {},
        )


def rebuild_graph(settings: Settings | None = None) -> int:
    settings = settings or get_settings()
    store = Store(settings.db_path())
    store.init_schema()
    store.clear_graph()
    index = store.portal_path_index()
    builder = GraphBuilder(index)
    count = 0
    for page_key, model in store.list_latest_snapshots():
        doc = PageDocument.model_validate(model)
        builder.project_document(page_key, doc)
        count += 1
    _wire_change_edges(builder, store)

    entity_rows = [
        (eid, etype, label, page_key, props)
        for eid, (etype, label, page_key, props) in builder.entities.items()
    ]
    edge_rows = [
        (eid, etype, src, dst, page_key, props)
        for eid, (etype, src, dst, page_key, props) in builder.edges.items()
    ]
    store.bulk_load_graph(entity_rows, edge_rows)
    store.rebuild_entity_fts()
    console.print(
        f"Graph rebuilt from {count} snapshots "
        f"({len(entity_rows)} entities, {len(edge_rows)} edges)"
    )
    return 0
