from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from tas_sync.parse.models import HttpEndpoint, PageDocument, Parameter, ResponseBody


@dataclass
class ChangeItem:
    category: str
    message: str
    severity: str = "docs"
    path: str = ""
    before: Any = None
    after: Any = None
    event: str = "modified"
    origin: str = "upstream"

    def as_detail(self) -> dict[str, Any]:
        return {
            "message": self.message,
            "severity": self.severity,
            "path": self.path,
            "before": self.before,
            "after": self.after,
            "event": self.event,
            "origin": self.origin,
        }


@dataclass
class PageChangeSet:
    page_key: str
    display_name: str
    portal_url: str
    is_new: bool = False
    items: list[ChangeItem] = field(default_factory=list)


def _param_map(params: list[Parameter]) -> dict[str, Parameter]:
    return {p.path: p for p in params}


def _append(
    items: list[ChangeItem],
    *,
    category: str,
    path: str,
    message: str,
    severity: str,
    before: Any = None,
    after: Any = None,
    event: str = "modified",
) -> None:
    items.append(
        ChangeItem(
            category=category,
            path=path,
            message=message,
            severity=severity,
            before=before,
            after=after,
            event=event,
        )
    )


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
        sev = "breaking" if p.required else "additive"
        _append(
            items,
            category=label,
            path=f"{label}.{name}",
            message=f"+ {label} field `{name}` ({p.param_type or 'unknown'}, {'required' if p.required else 'optional'})",
            severity=sev,
            after=p.param_type,
            event="modified",
        )
    for name in sorted(set(old_map) - set(new_map)):
        _append(
            items,
            category=label,
            path=f"{label}.{name}",
            message=f"- {label} field `{name}` removed",
            severity="breaking",
            before=old_map[name].param_type,
            event="modified",
        )
    for name in sorted(set(old_map) & set(new_map)):
        o, n = old_map[name], new_map[name]
        if o.param_type != n.param_type:
            _append(
                items,
                category=label,
                path=f"{label}.{name}",
                message=f"! {label} field `{name}` type {o.param_type!r} -> {n.param_type!r}",
                severity="breaking",
                before=o.param_type,
                after=n.param_type,
            )
        if o.required != n.required:
            if n.required:
                _append(
                    items,
                    category=label,
                    path=f"{label}.{name}.required",
                    message=f"! {label} field `{name}` became required",
                    severity="breaking",
                    before=o.required,
                    after=n.required,
                )
            else:
                _append(
                    items,
                    category=label,
                    path=f"{label}.{name}.required",
                    message=f"! {label} field `{name}` became optional",
                    severity="additive",
                    before=o.required,
                    after=n.required,
                )


def _response_field_map(body: ResponseBody) -> dict[str, Parameter]:
    return {p.path: p for p in body.parameters}


def _diff_response_bodies(
    old: list[ResponseBody],
    new: list[ResponseBody],
    items: list[ChangeItem],
) -> None:
    old_by_code = {b.status_code: b for b in old if b.status_code}
    new_by_code = {b.status_code: b for b in new if b.status_code}
    for code in sorted(set(new_by_code) - set(old_by_code)):
        _append(
            items,
            category="status",
            path=f"response.{code}",
            message=f"+ response body for status {code}",
            severity="additive",
            event="modified",
        )
    for code in sorted(set(old_by_code) - set(new_by_code)):
        _append(
            items,
            category="status",
            path=f"response.{code}",
            message=f"- response body for status {code} removed",
            severity="breaking",
            event="modified",
        )
    for code in sorted(set(old_by_code) & set(new_by_code)):
        _diff_params(
            old_by_code[code].parameters,
            new_by_code[code].parameters,
            label=f"response.{code}",
            items=items,
        )


def _diff_scopes(old: list[str], new: list[str], items: list[ChangeItem]) -> None:
    old_set, new_set = set(old), set(new)
    for scope in sorted(new_set - old_set):
        _append(
            items,
            category="scope",
            path=f"scopes.{scope}",
            message=f"+ scope `{scope}`",
            severity="breaking",
            after=scope,
        )
    for scope in sorted(old_set - new_set):
        _append(
            items,
            category="scope",
            path=f"scopes.{scope}",
            message=f"- scope `{scope}` removed",
            severity="additive",
            before=scope,
        )


def _diff_samples(old: list[Any], new: list[Any], items: list[ChangeItem]) -> None:
    for idx in range(max(len(old), len(new))):
        path = f"sample[{idx}]"
        if idx >= len(old):
            _append(
                items,
                category="sample",
                path=path,
                message=f"+ code sample [{idx}]",
                severity="docs",
                event="modified",
            )
        elif idx >= len(new):
            _append(
                items,
                category="sample",
                path=path,
                message=f"- code sample [{idx}] removed",
                severity="docs",
                event="modified",
            )
        elif (old[idx].get("content") if isinstance(old[idx], dict) else getattr(old[idx], "content", "")) != (
            new[idx].get("content") if isinstance(new[idx], dict) else getattr(new[idx], "content", "")
        ):
            _append(
                items,
                category="sample",
                path=path,
                message=f"! code sample [{idx}] changed",
                severity="docs",
                event="modified",
            )


def _diff_text_field(
    field_name: str,
    old: str,
    new: str,
    items: list[ChangeItem],
    *,
    category: str = "endpoint",
) -> None:
    if old.strip() == new.strip():
        return
    _append(
        items,
        category=category,
        path=field_name,
        message=f"! {field_name} updated",
        severity="docs",
        before=old[:200] if old else None,
        after=new[:200] if new else None,
    )


def _diff_endpoint(old: HttpEndpoint | None, new: HttpEndpoint | None, items: list[ChangeItem]) -> None:
    if old is None and new is None:
        return
    if old is None and new is not None:
        _append(
            items,
            category="endpoint",
            path="endpoint",
            message=f"+ HTTP {new.method} {new.title}",
            severity="additive",
            event="added",
        )
        return
    if old is not None and new is None:
        _append(
            items,
            category="endpoint",
            path="endpoint",
            message="- HTTP endpoint removed",
            severity="breaking",
            event="removed",
        )
        return
    assert old is not None and new is not None
    if old.method != new.method or old.resource_url != new.resource_url:
        _append(
            items,
            category="endpoint",
            path="endpoint.url",
            message=f"! endpoint {old.method} {old.resource_url} -> {new.method} {new.resource_url}",
            severity="breaking",
            before=f"{old.method} {old.resource_url}",
            after=f"{new.method} {new.resource_url}",
        )
    _diff_text_field("description", old.description, new.description, items)
    _diff_text_field("auth_context", old.auth_context, new.auth_context, items)
    _diff_text_field("data_format", old.data_format, new.data_format, items)
    _diff_scopes(old.scopes, new.scopes, items)
    _diff_params(old.headers, new.headers, label="header", items=items)
    _diff_params(old.uri_parameters, new.uri_parameters, label="uri", items=items)
    _diff_params(old.body_parameters, new.body_parameters, label="body", items=items)
    _diff_response_bodies(old.response_bodies, new.response_bodies, items)

    old_codes = {s.code for s in old.status_codes}
    new_codes = {s.code for s in new.status_codes}
    for code in sorted(new_codes - old_codes):
        _append(
            items,
            category="status",
            path=f"status.{code}",
            message=f"+ status code {code}",
            severity="additive",
        )
    for code in sorted(old_codes - new_codes):
        _append(
            items,
            category="status",
            path=f"status.{code}",
            message=f"- status code {code} removed",
            severity="breaking",
        )

    old_samples = [s.model_dump(mode="json") for s in old.code_samples]
    new_samples = [s.model_dump(mode="json") for s in new.code_samples]
    _diff_samples(old_samples, new_samples, items)


_PROSE_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)


def diff_prose_sections(old_md: str, new_md: str) -> list[ChangeItem]:
    def sections(md: str) -> dict[str, str]:
        blocks: dict[str, str] = {}
        current = "#root"
        buf: list[str] = []
        for line in md.splitlines():
            m = _PROSE_HEADING_RE.match(line)
            if m:
                if buf:
                    blocks[current] = "\n".join(buf).strip()
                slug = re.sub(r"[^\w]+", "-", m.group(2).strip().lower()).strip("-") or "section"
                current = f"#{slug}"
                buf = [line]
            else:
                buf.append(line)
        if buf:
            blocks[current] = "\n".join(buf).strip()
        return blocks

    old_s, new_s = sections(old_md or ""), sections(new_md or "")
    items: list[ChangeItem] = []
    for key in sorted(set(new_s) - set(old_s)):
        _append(
            items,
            category="prose",
            path=key,
            message=f"+ prose section {key}",
            severity="docs",
            event="modified",
        )
    for key in sorted(set(old_s) - set(new_s)):
        _append(
            items,
            category="prose",
            path=key,
            message=f"- prose section {key} removed",
            severity="docs",
            event="modified",
        )
    for key in sorted(set(old_s) & set(new_s)):
        if old_s[key].strip() != new_s[key].strip():
            _append(
                items,
                category="prose",
                path=key,
                message=f"! prose section {key} changed",
                severity="docs",
                before=old_s[key][:120],
                after=new_s[key][:120],
            )
    return items


def _diff_page_metadata(previous: dict[str, Any], current: PageDocument, items: list[ChangeItem]) -> None:
    if previous.get("display_name") != current.display_name:
        _append(
            items,
            category="page",
            path="display_name",
            message=f"! renamed {previous.get('display_name')!r} -> {current.display_name!r}",
            severity="docs",
            before=previous.get("display_name"),
            after=current.display_name,
            event="renamed",
        )
    if previous.get("url_path") != current.url_path or previous.get("breadcrumb") != current.breadcrumb:
        _append(
            items,
            category="page",
            path="breadcrumb",
            message="! page moved (breadcrumb or url_path changed)",
            severity="docs",
            before=previous.get("breadcrumb"),
            after=current.breadcrumb,
            event="moved",
        )


def diff_documents(
    *,
    page_key: str,
    previous: dict[str, Any] | None,
    current: PageDocument,
    origin: str = "upstream",
) -> PageChangeSet:
    cs = PageChangeSet(
        page_key=page_key,
        display_name=current.display_name,
        portal_url=current.portal_url,
        is_new=previous is None,
    )
    if previous is None:
        cs.items.append(
            ChangeItem(
                category="page",
                message="New page discovered",
                severity="additive",
                event="added",
                origin=origin,
            )
        )
        return cs

    _diff_page_metadata(previous, current, cs.items)

    prev_ep_data = previous.get("endpoint")
    if current.endpoint or prev_ep_data:
        old_ep = HttpEndpoint.model_validate(prev_ep_data) if prev_ep_data else None
        _diff_endpoint(old_ep, current.endpoint, cs.items)

    old_prose = str(previous.get("prose_markdown") or "")
    new_prose = str(current.prose_markdown or "")
    if old_prose or new_prose:
        for item in diff_prose_sections(old_prose, new_prose):
            item.origin = origin
            cs.items.append(item)

    for item in cs.items:
        item.origin = origin

    if previous.get("content_hash") != current.content_hash and not cs.items:
        cs.items.append(
            ChangeItem(
                category="content",
                message="Page content changed (non-structured diff)",
                severity="docs",
                origin=origin,
            )
        )
    return cs
