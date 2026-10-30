from __future__ import annotations

from apiripple.diff.engine import ChangeItem, diff_documents
from apiripple.parse.models import (
    HttpEndpoint,
    PageDocument,
    PageKind,
    Parameter,
    ResponseBody,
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


def _diff_eps(prev: HttpEndpoint, curr: HttpEndpoint) -> list[ChangeItem]:
    p = _http_doc()
    c = _http_doc()
    p.endpoint = prev
    c.endpoint = curr
    c.content_hash = "sha256:2"
    return diff_documents(page_key="k", previous=p.model_snapshot(), current=c).items


def test_remove_response_field_is_breaking() -> None:
    prev = HttpEndpoint(
        method="POST",
        response_bodies=[
            ResponseBody(
                status_code="200",
                parameters=[Parameter(name="id", param_type="string", required=True)],
            )
        ],
    )
    curr = HttpEndpoint(
        method="POST", response_bodies=[ResponseBody(status_code="200", parameters=[])]
    )
    items = _diff_eps(prev, curr)
    assert any(i.severity == "breaking" and "removed" in i.message for i in items)
    assert any(i.path.startswith("response.200") for i in items)


def test_retype_field_is_breaking() -> None:
    prev = HttpEndpoint(
        method="POST",
        body_parameters=[Parameter(name="x", param_type="string", required=False)],
    )
    curr = HttpEndpoint(
        method="POST",
        body_parameters=[Parameter(name="x", param_type="integer", required=False)],
    )
    items = _diff_eps(prev, curr)
    assert any(i.severity == "breaking" and "type" in i.message for i in items)


def test_drop_scope_is_additive() -> None:
    prev = HttpEndpoint(method="GET", scopes=["data:read", "data:write"])
    curr = HttpEndpoint(method="GET", scopes=["data:read"])
    items = _diff_eps(prev, curr)
    scope_items = [i for i in items if i.category == "scope"]
    assert len(scope_items) == 1
    assert scope_items[0].severity == "additive"
    assert "data:write" in scope_items[0].message


def test_add_scope_is_breaking() -> None:
    prev = HttpEndpoint(method="GET", scopes=["data:read"])
    curr = HttpEndpoint(method="GET", scopes=["data:read", "data:write"])
    items = _diff_eps(prev, curr)
    assert any(i.category == "scope" and i.severity == "breaking" for i in items)


def test_interval_summary_counts_match_store(tmp_path) -> None:
    from apiripple.store.db import Store

    store = Store(tmp_path / "state.db")
    store.init_schema()
    run_a = store.start_run(kind="sync")
    store.record_change(run_a, "k1", "body", {"message": "a", "severity": "breaking"})
    store.record_change(run_a, "k2", "scope", {"message": "b", "severity": "additive"})
    run_b = store.start_run(kind="sync")
    store.record_change(run_b, "k3", "prose", {"message": "c", "severity": "docs"})
    store.finish_run(
        run_a,
        status="success",
        pages_total=1,
        pages_ok=1,
        pages_not_modified=0,
        pages_failed=0,
        summary={},
    )
    store.finish_run(
        run_b,
        status="success",
        pages_total=1,
        pages_ok=1,
        pages_not_modified=0,
        pages_failed=0,
        summary={},
    )

    summary = store.summarize_changes(from_run_id=run_a, to_run_id=run_b)
    assert summary["total"] == 3
    assert summary["by_severity"]["breaking"] == 1
    assert summary["by_severity"]["additive"] == 1
    assert summary["by_severity"]["docs"] == 1
