from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from tas_sync.parse.models import HttpEndpoint, PageDocument, Parameter


@dataclass
class ChangeItem:
    category: str
    message: str
    severity: str = "info"


@dataclass
class PageChangeSet:
    page_key: str
    display_name: str
    portal_url: str
    is_new: bool = False
    items: list[ChangeItem] = field(default_factory=list)


def _param_map(params: list[Parameter]) -> dict[str, Parameter]:
    return {p.path: p for p in params}


def _diff_params(
    old: list[Parameter],
    new: list[Parameter],
    *,
    label: str,
    items: list[ChangeItem],
) -> None:
    old_map = _param_map(old)
    new_map = _param_map(new)
    for name in sorted(set(new_map) - set(old_map)):
        p = new_map[name]
        items.append(
            ChangeItem(
                category=label,
                message=f"+ {label} field `{name}` ({p.param_type or 'unknown'}, {'required' if p.required else 'optional'})",
                severity="add",
            )
        )
    for name in sorted(set(old_map) - set(new_map)):
        items.append(
            ChangeItem(
                category=label,
                message=f"- {label} field `{name}` removed",
                severity="remove",
            )
        )
    for name in sorted(set(old_map) & set(new_map)):
        o, n = old_map[name], new_map[name]
        if o.param_type != n.param_type:
            items.append(
                ChangeItem(
                    category=label,
                    message=f"! {label} field `{name}` type {o.param_type!r} -> {n.param_type!r}",
                    severity="change",
                )
            )
        if o.required != n.required:
            state = "required" if n.required else "optional"
            items.append(
                ChangeItem(
                    category=label,
                    message=f"! {label} field `{name}` became {state}",
                    severity="change",
                )
            )


def _diff_endpoint(old: HttpEndpoint | None, new: HttpEndpoint | None, items: list[ChangeItem]) -> None:
    if old is None and new is None:
        return
    if old is None and new is not None:
        items.append(ChangeItem(category="endpoint", message=f"+ HTTP {new.method} {new.title}", severity="add"))
        return
    if old is not None and new is None:
        items.append(ChangeItem(category="endpoint", message=f"- HTTP endpoint removed", severity="remove"))
        return
    assert old is not None and new is not None
    if old.method != new.method or old.resource_url != new.resource_url:
        items.append(
            ChangeItem(
                category="endpoint",
                message=f"! endpoint {old.method} {old.resource_url} -> {new.method} {new.resource_url}",
                severity="change",
            )
        )
    _diff_params(old.headers, new.headers, label="header", items=items)
    _diff_params(old.uri_parameters, new.uri_parameters, label="uri", items=items)
    _diff_params(old.body_parameters, new.body_parameters, label="body", items=items)

    old_codes = {s.code for s in old.status_codes}
    new_codes = {s.code for s in new.status_codes}
    for code in sorted(new_codes - old_codes):
        items.append(ChangeItem(category="status", message=f"+ status code {code}", severity="add"))
    for code in sorted(old_codes - new_codes):
        items.append(ChangeItem(category="status", message=f"- status code {code} removed", severity="remove"))


def diff_documents(
    *,
    page_key: str,
    previous: dict[str, Any] | None,
    current: PageDocument,
) -> PageChangeSet:
    cs = PageChangeSet(
        page_key=page_key,
        display_name=current.display_name,
        portal_url=current.portal_url,
        is_new=previous is None,
    )
    if previous is None:
        cs.items.append(
            ChangeItem(category="page", message="New page discovered", severity="add")
        )
        return cs

    prev_endpoint = previous.get("endpoint")
    curr_endpoint = current.endpoint.model_dump(mode="json") if current.endpoint else None
    if prev_endpoint != curr_endpoint:
        old_ep = HttpEndpoint.model_validate(prev_endpoint) if prev_endpoint else None
        _diff_endpoint(old_ep, current.endpoint, cs.items)

    if previous.get("content_hash") != current.content_hash and not cs.items:
        cs.items.append(
            ChangeItem(
                category="content",
                message="Page content changed (non-structured diff)",
                severity="change",
            )
        )
    return cs
