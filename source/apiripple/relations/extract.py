from __future__ import annotations

from apiripple.parse.models import PageDocument


def extract_relations(doc: PageDocument) -> list[tuple[str, str, str, str]]:
    """Return (from_doc_id, rel_type, to_ref, context) rows for storage (GRAPH-6)."""
    out: list[tuple[str, str, str, str]] = []
    pid = doc.page_id
    for ref in doc.cross_refs or []:
        rel = "external_link"
        if ref.href.startswith("/en/docs/"):
            rel = ref.context or "see_also"
        elif ref.context in ("see_also", "where_used", "body"):
            rel = ref.context
        out.append((pid, rel, ref.href, ref.text or ""))
    if doc.endpoint and doc.endpoint.resource_url:
        out.append((pid, "http_resource", doc.endpoint.resource_url, doc.endpoint.method or ""))
    return out
