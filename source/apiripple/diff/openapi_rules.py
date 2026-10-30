"""Native OpenAPI operation diff (v4 A5, doc 33 section 3).

Every item carries the rule that produced it. The risk words follow doc 33:

- ``breaking``: a structured rule with a before and an after proves a client can fail
  (a field or parameter removed, a type changed, a status code removed from the contract).
- ``potential_breaking``: a client may fail (a required parameter added, an optional one became
  required, a scope added).
- ``non_breaking``: a structured difference that cannot fail an existing client.
- ``docs``: wording only.

Anything the rules do not cover is not labelled at all; it never becomes ``breaking`` by default.
"""

from __future__ import annotations

from typing import Any

from apiripple.diff.engine import ChangeItem, PageChangeSet
from apiripple.parse.models import HttpEndpoint, PageDocument, Parameter

DETECTOR = "openapi-native@1"


def _item(
    category: str,
    path: str,
    message: str,
    severity: str,
    rule: str,
    *,
    before: Any = None,
    after: Any = None,
    event: str = "modified",
) -> ChangeItem:
    return ChangeItem(
        category=category,
        path=path,
        message=message,
        severity=severity,
        before=before,
        after=after,
        event=event,
        rule=f"openapi:{rule}",
        detector=DETECTOR,
    )


def _by_path(params: list[Parameter]) -> dict[str, Parameter]:
    return {p.path: p for p in params}


def _diff_request_params(
    label: str, old: list[Parameter], new: list[Parameter], items: list[ChangeItem]
) -> None:
    o, n = _by_path(old), _by_path(new)
    for name in sorted(set(n) - set(o)):
        p = n[name]
        if p.required:
            items.append(
                _item(
                    label,
                    f"{label}.{name}",
                    f"+ required {label} `{name}` ({p.param_type})",
                    "potential_breaking",
                    "param-required-added",
                    after=p.param_type,
                )
            )
        else:
            items.append(
                _item(
                    label,
                    f"{label}.{name}",
                    f"+ optional {label} `{name}` ({p.param_type})",
                    "non_breaking",
                    "param-optional-added",
                    after=p.param_type,
                )
            )
    for name in sorted(set(o) - set(n)):
        items.append(
            _item(
                label,
                f"{label}.{name}",
                f"- {label} `{name}` removed",
                "breaking",
                "param-removed",
                before=o[name].param_type,
            )
        )
    for name in sorted(set(o) & set(n)):
        a, b = o[name], n[name]
        if a.param_type != b.param_type:
            items.append(
                _item(
                    label,
                    f"{label}.{name}",
                    f"! {label} `{name}` type {a.param_type!r} -> {b.param_type!r}",
                    "breaking",
                    "param-type-changed",
                    before=a.param_type,
                    after=b.param_type,
                )
            )
        if a.required != b.required:
            became = b.required
            items.append(
                _item(
                    label,
                    f"{label}.{name}.required",
                    f"! {label} `{name}` became {'required' if became else 'optional'}",
                    "potential_breaking" if became else "non_breaking",
                    "param-became-required" if became else "param-became-optional",
                    before=a.required,
                    after=b.required,
                )
            )
        if a.description != b.description:
            items.append(
                _item(
                    "description",
                    f"{label}.{name}.description",
                    f"~ {label} `{name}` description changed",
                    "docs",
                    "description-changed",
                )
            )


def _diff_responses(old: HttpEndpoint, new: HttpEndpoint, items: list[ChangeItem]) -> None:
    o = {r.status_code: _by_path(r.parameters) for r in old.response_bodies}
    n = {r.status_code: _by_path(r.parameters) for r in new.response_bodies}
    for code in sorted(set(o) & set(n)):
        for name in sorted(set(n[code]) - set(o[code])):
            items.append(
                _item(
                    "response",
                    f"response.{code}.{name}",
                    f"+ response {code} field `{name}`",
                    "non_breaking",
                    "response-field-added",
                    after=n[code][name].param_type,
                )
            )
        for name in sorted(set(o[code]) - set(n[code])):
            items.append(
                _item(
                    "response",
                    f"response.{code}.{name}",
                    f"- response {code} field `{name}` removed",
                    "breaking",
                    "response-field-removed",
                    before=o[code][name].param_type,
                )
            )
        for name in sorted(set(o[code]) & set(n[code])):
            a, b = o[code][name], n[code][name]
            if a.param_type != b.param_type:
                items.append(
                    _item(
                        "response",
                        f"response.{code}.{name}",
                        f"! response {code} field `{name}` type {a.param_type!r} -> {b.param_type!r}",  # noqa: E501
                        "breaking",
                        "response-field-type-changed",
                        before=a.param_type,
                        after=b.param_type,
                    )
                )
    old_codes = {s.code for s in old.status_codes}
    new_codes = {s.code for s in new.status_codes}
    for code in sorted(new_codes - old_codes):
        items.append(
            _item(
                "status", f"status.{code}", f"+ status code {code}", "non_breaking", "status-added"
            )
        )
    for code in sorted(old_codes - new_codes):
        items.append(
            _item(
                "status",
                f"status.{code}",
                f"- status code {code} removed",
                "potential_breaking",
                "status-removed",
            )
        )


def _diff_security(old: HttpEndpoint, new: HttpEndpoint, items: list[ChangeItem]) -> None:
    for scope in sorted(set(new.scopes) - set(old.scopes)):
        items.append(
            _item(
                "scope",
                f"scope.{scope}",
                f"+ scope `{scope}` required",
                "potential_breaking",
                "scope-added",
                after=scope,
            )
        )
    for scope in sorted(set(old.scopes) - set(new.scopes)):
        items.append(
            _item(
                "scope",
                f"scope.{scope}",
                f"- scope `{scope}` no longer required",
                "non_breaking",
                "scope-removed",
                before=scope,
            )
        )
    if old.auth_context != new.auth_context:
        items.append(
            _item(
                "scope",
                "auth",
                f"! security scheme {old.auth_context or 'none'!r} -> {new.auth_context or 'none'!r}",  # noqa: E501
                "potential_breaking",
                "security-scheme-changed",
                before=old.auth_context,
                after=new.auth_context,
            )
        )


def diff_openapi(key: str, previous: dict[str, Any] | None, current: PageDocument) -> PageChangeSet:
    change_set = PageChangeSet(
        page_key=key,
        display_name=current.display_name,
        portal_url=current.portal_url,
        is_new=previous is None,
    )
    if previous is None:
        change_set.items.append(
            _item(
                "page",
                "operation",
                f"+ operation {current.display_name}",
                "non_breaking",
                "operation-added",
                event="added",
            )
        )
        return change_set

    old = HttpEndpoint.model_validate(previous["endpoint"]) if previous.get("endpoint") else None
    new = current.endpoint
    items = change_set.items
    if old is not None and new is not None:
        _diff_request_params("header", old.headers, new.headers, items)
        _diff_request_params("uri", old.uri_parameters, new.uri_parameters, items)
        _diff_request_params("body", old.body_parameters, new.body_parameters, items)
        _diff_responses(old, new, items)
        _diff_security(old, new, items)
        if old.data_format != new.data_format:
            items.append(
                _item(
                    "body",
                    "content-type",
                    f"! request content types {old.data_format!r} -> {new.data_format!r}",
                    "potential_breaking",
                    "content-type-changed",
                    before=old.data_format,
                    after=new.data_format,
                )
            )
        if old.title != new.title:
            items.append(
                _item("description", "summary", "~ summary changed", "docs", "summary-changed")
            )
    if str(previous.get("prose_markdown") or "") != current.prose_markdown:
        items.append(
            _item(
                "description", "description", "~ description changed", "docs", "description-changed"
            )
        )
    return change_set
