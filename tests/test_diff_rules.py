"""PIPE-4 diff rule table — keyed samples, request/response severities, SDK members."""

from __future__ import annotations

from apiripple.diff.engine import diff_documents, diff_prose_sections
from apiripple.parse.models import (
    CodeSample,
    HttpEndpoint,
    PageDocument,
    PageKind,
    Parameter,
    ResponseBody,
    SdkMember,
    StatusCode,
)


def _http_doc(**endpoint_kw) -> PageDocument:
    return PageDocument(
        source_id="acc_v1",
        display_name="Batch create",
        url_path="assets-assets-batch-create-POST-v2",
        cdn_source="s.html",
        portal_url="https://example.com/",
        kind=PageKind.HTTP_REFERENCE,
        endpoint=HttpEndpoint(**endpoint_kw),
        content_hash="sha256:1",
    )


def _diff_eps(prev: HttpEndpoint, curr: HttpEndpoint) -> list:
    p = _http_doc()
    c = _http_doc()
    p.endpoint = prev
    c.endpoint = curr
    c.content_hash = "sha256:2"
    return diff_documents(page_key="k", previous=p.model_snapshot(), current=c).items


def test_add_required_response_field_is_additive() -> None:
    prev = HttpEndpoint(
        method="POST",
        response_bodies=[ResponseBody(status_code="200", parameters=[])],
    )
    curr = HttpEndpoint(
        method="POST",
        response_bodies=[
            ResponseBody(
                status_code="200",
                parameters=[Parameter(name="id", param_type="string", required=True)],
            )
        ],
    )
    items = _diff_eps(prev, curr)
    assert len([i for i in items if "response.200" in i.path]) == 1
    assert all(i.severity == "additive" for i in items if i.path.startswith("response.200"))


def test_status_code_description_change() -> None:
    prev = HttpEndpoint(method="GET", status_codes=[StatusCode(code="200", description="OK")])
    curr = HttpEndpoint(method="GET", status_codes=[StatusCode(code="200", description="Success")])
    items = _diff_eps(prev, curr)
    assert any(i.path == "status.200.description" and i.severity == "docs" for i in items)


def test_deprecation_in_description() -> None:
    prev = HttpEndpoint(method="GET", description="Stable endpoint.")
    curr = HttpEndpoint(method="GET", description="This endpoint is deprecated.")
    items = _diff_eps(prev, curr)
    assert any(i.category == "deprecation" and i.severity == "breaking" for i in items)


def test_sample_insert_at_index_zero_one_item() -> None:
    prev = HttpEndpoint(method="GET", code_samples=[CodeSample(language="curl", content="a")])
    curr = HttpEndpoint(
        method="GET",
        code_samples=[
            CodeSample(language="python", content="print(1)"),
            CodeSample(language="curl", content="a"),
        ],
    )
    items = _diff_eps(prev, curr)
    sample_items = [i for i in items if i.category == "sample"]
    assert len(sample_items) == 1
    assert sample_items[0].message.startswith("+ code sample")


def test_remove_sdk_member_is_breaking() -> None:
    prev = PageDocument(
        source_id="acc_v1",
        display_name="Class",
        url_path="sdk-class",
        cdn_source="s.html",
        portal_url="https://example.com/",
        kind=PageKind.SDK_CLASS,
        sdk_members=[SdkMember(name="foo", member_type="method", signature="foo()")],
        content_hash="1",
    )
    curr = prev.model_copy(deep=True)
    curr.sdk_members = []
    curr.content_hash = "2"
    items = diff_documents(page_key="k", previous=prev.model_snapshot(), current=curr).items
    assert any(i.category == "sdk_member" and i.severity == "breaking" for i in items)


def test_whitespace_only_prose_no_change() -> None:
    old = "# Title\n\nHello   world\n"
    new = "# Title\n\nHello world\n"
    assert diff_prose_sections(old, new) == []
