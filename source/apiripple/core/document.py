from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from apiripple.parse.models import PageDocument, PageKind


class Operation(BaseModel):
    method: str = ""
    path_template: str = ""
    summary: str = ""
    description: str = ""
    security_scopes: list[str] = Field(default_factory=list)
    auth_context: str = ""
    deprecated: bool = False


class Document(BaseModel):
    """Source-neutral document (APS fields live in ``ext``)."""

    doc_id: str
    source_id: str
    adapter: str = "aps_toc"
    kind: str
    title: str
    breadcrumb: list[str] = Field(default_factory=list)
    canonical_url: str = ""
    body_md: str = ""
    operation: Operation | None = None
    ext: dict[str, Any] = Field(default_factory=dict)
    normalized_hash: str = ""


def document_from_page(doc: PageDocument, *, adapter: str = "aps_toc") -> Document:
    op: Operation | None = None
    if doc.endpoint and doc.endpoint.method:
        op = Operation(
            method=doc.endpoint.method,
            path_template=doc.endpoint.resource_url or "",
            summary=doc.endpoint.title,
            description=doc.endpoint.description,
            security_scopes=list(doc.endpoint.scopes or []),
            auth_context=doc.endpoint.auth_context or "",
        )
    return Document(
        doc_id=doc.page_id,
        source_id=doc.source_id,
        adapter=adapter,
        kind=doc.kind.value if isinstance(doc.kind, PageKind) else str(doc.kind),
        title=doc.display_name,
        breadcrumb=list(doc.breadcrumb or []),
        canonical_url=doc.portal_url,
        body_md=doc.prose_markdown,
        operation=op,
        ext={
            "aps": {
                "cdn_source": doc.cdn_source,
                "api_title": doc.api_title,
                "api_name": doc.api_name,
                "doc_version": doc.doc_version,
            }
        },
        normalized_hash=doc.content_hash,
    )
