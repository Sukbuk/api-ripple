"""Docs-versus-spec drift for one domain (v4 A5, doc 33 section 3).

A domain with both a documentation source (HTML reference pages) and a spec source (OpenAPI) can
disagree: an operation the spec has and the docs lack, one the docs describe and the spec lacks,
or a parameter whose requirement differs. The report states those facts. It makes no risk claim:
which side is right is not something this code can know.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from apiripple.parse.models import HttpEndpoint, PageDocument
from apiripple.pipeline.document_base import current_document_model
from apiripple.registry.repo import RegistryRepo
from apiripple.store.db import Store

SPEC_ADAPTERS = ("openapi",)
DOCS_ADAPTERS = ("aps_toc", "url_list")
MAX_ITEMS = 200

_TEMPLATE = re.compile(r"\{[^}/]*\}|:[A-Za-z_][\w-]*|<[^>/]*>")


def normalise_path(url: str) -> str:
    """``https://h/v1/items/:id/`` and ``/v1/items/{itemId}`` become ``/v1/items/{}``."""
    path = urlsplit(url).path if "://" in url else url.split("?")[0]
    path = _TEMPLATE.sub("{}", path).rstrip("/") or "/"
    return path if path.startswith("/") else "/" + path


@dataclass(frozen=True)
class Operation:
    method: str
    path: str
    source_id: str
    page_id: str
    title: str
    uri: dict[str, bool] = field(default_factory=dict)
    body: dict[str, bool] = field(default_factory=dict)

    @property
    def key(self) -> str:
        return f"{self.method} {self.path}"


def to_operation(source_id: str, page_id: str, doc: PageDocument) -> Operation | None:
    ep: HttpEndpoint | None = doc.endpoint
    if ep is None or not ep.method or not ep.resource_url:
        return None
    return Operation(
        method=ep.method.upper(),
        path=normalise_path(ep.resource_url),
        source_id=source_id,
        page_id=page_id,
        title=doc.display_name,
        uri={p.name.lower(): p.required for p in ep.uri_parameters},
        body={p.path.lower(): p.required for p in ep.body_parameters},
    )


def _match(spec_op: Operation, docs: list[Operation]) -> Operation | None:
    """Docs usually spell the full path and a spec only its own, so a suffix match counts."""
    exact = [d for d in docs if d.method == spec_op.method and d.path == spec_op.path]
    if exact:
        return exact[0]
    tails = [
        d
        for d in docs
        if d.method == spec_op.method
        and spec_op.path != "/"
        and (d.path.endswith(spec_op.path) or spec_op.path.endswith(d.path))
    ]
    return tails[0] if len(tails) == 1 else None


def _param_notes(label: str, spec: dict[str, bool], docs: dict[str, bool]) -> list[str]:
    notes: list[str] = []
    for name in sorted(set(spec) - set(docs)):
        notes.append(f"{label} `{name}` is in the spec but not in the docs")
    for name in sorted(set(docs) - set(spec)):
        notes.append(f"{label} `{name}` is in the docs but not in the spec")
    for name in sorted(set(spec) & set(docs)):
        if spec[name] != docs[name]:
            notes.append(
                f"{label} `{name}` is {'required' if spec[name] else 'optional'} in the spec "
                f"and {'required' if docs[name] else 'optional'} in the docs"
            )
    return notes


def compare(spec_ops: list[Operation], docs_ops: list[Operation]) -> dict[str, Any]:
    spec_only: list[dict[str, str]] = []
    mismatches: list[dict[str, Any]] = []
    matched_docs: set[str] = set()
    matched = 0
    for op in sorted(spec_ops, key=lambda o: o.key):
        found = _match(op, docs_ops)
        if found is None:
            spec_only.append({"operation": op.key, "source_id": op.source_id})
            continue
        matched += 1
        matched_docs.add(found.page_id)
        notes = _param_notes("parameter", op.uri, found.uri) + _param_notes(
            "body field", op.body, found.body
        )
        if notes:
            mismatches.append(
                {
                    "operation": op.key,
                    "spec_source_id": op.source_id,
                    "docs_source_id": found.source_id,
                    "docs_page": found.title,
                    "notes": notes[:20],
                }
            )
    docs_only = [
        {"operation": d.key, "source_id": d.source_id, "page": d.title}
        for d in sorted(docs_ops, key=lambda o: o.key)
        if d.page_id not in matched_docs
    ]
    return {
        "counts": {
            "spec_operations": len(spec_ops),
            "docs_operations": len(docs_ops),
            "matched": matched,
            "spec_only": len(spec_only),
            "docs_only": len(docs_only),
            "mismatched": len(mismatches),
        },
        "spec_only": spec_only[:MAX_ITEMS],
        "docs_only": docs_only[:MAX_ITEMS],
        "mismatches": mismatches[:MAX_ITEMS],
    }


def build_drift(store: Store, domain_id: str) -> dict[str, Any]:
    repo = RegistryRepo(store)
    repo.require_domain(domain_id)
    sources = repo.list_sources(domain_id=domain_id)
    spec_sources = [s for s in sources if s["adapter"] in SPEC_ADAPTERS]
    docs_sources = [s for s in sources if s["adapter"] in DOCS_ADAPTERS]
    if not spec_sources or not docs_sources:
        missing = "spec source (OpenAPI)" if not spec_sources else "documentation source"
        return {
            "applicable": False,
            "reason": f"Drift needs both kinds of source in one domain; this one has no {missing}.",
            "spec_sources": [s["id"] for s in spec_sources],
            "docs_sources": [s["id"] for s in docs_sources],
        }

    def operations(group: list[dict[str, Any]]) -> list[Operation]:
        out: list[Operation] = []
        for src in group:
            for row in store.source_pages(src["id"]):
                snap = current_document_model(
                    store, page_id=row["page_id"], page_key=row["page_key"]
                )
                if not snap:
                    continue
                op = to_operation(src["id"], row["page_id"], PageDocument.model_validate(snap))
                if op:
                    out.append(op)
        return out

    report = compare(operations(spec_sources), operations(docs_sources))
    return {
        "applicable": True,
        "reason": "",
        "spec_sources": [s["id"] for s in spec_sources],
        "docs_sources": [s["id"] for s in docs_sources],
        **report,
    }
