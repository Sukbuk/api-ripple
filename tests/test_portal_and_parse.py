from pathlib import Path

FIXTURE = Path(__file__).parent / "fixtures" / "assets-batch-create.html"


def test_portal_url_inserts_version():
    from apiripple.discovery.portal_url import build_portal_url

    chain = ["acc", "reference", "http", None, None, "assets-assets-batch-create-POST-v2"]
    url = build_portal_url(
        "https://aps.autodesk.com/en/docs",
        chain,
        "v1",
    )
    assert url == (
        "https://aps.autodesk.com/en/docs/acc/v1/reference/http/"
        "assets-assets-batch-create-POST-v2/"
    )


def test_parse_http_reference():
    from apiripple.discovery.toc import DiscoveredPage
    from apiripple.parse.html_parser import parse_html_page

    html = FIXTURE.read_bytes()
    page = DiscoveredPage(
        source_id="acc_v1",
        api_name="acc",
        api_title="ACC",
        doc_version="v1",
        display_name="POST assets:batch-create V2",
        url_path="assets-assets-batch-create-POST-v2",
        cdn_source="acs-acs-api-documentation-main-52/acc/v1/reference/http/assets/assets-batch-create-POST-v2.html",
        portal_url="https://aps.autodesk.com/en/docs/acc/v1/reference/http/assets-assets-batch-create-POST-v2/",
        breadcrumb=["API Reference", "HTTP Specification", "Assets", "POST assets:batch-create V2"],
    )
    doc = parse_html_page(page, html)
    assert doc.endpoint is not None
    assert doc.endpoint.method == "POST"
    assert "developer.api.autodesk.com" in doc.endpoint.resource_url
    assert "data:write" in doc.endpoint.scopes
    assert any(p.name == "clientAssetId" for p in doc.endpoint.body_parameters)
    assert any(r.href.startswith("/en/docs/") for r in doc.cross_refs)


def test_status_codes_parse_without_glued_labels() -> None:
    """v6 P0.5 (T4): APS status table keeps code and label separate."""
    from apiripple.discovery.toc import DiscoveredPage
    from apiripple.parse.html_parser import parse_html_page

    html = FIXTURE.read_bytes()
    page = DiscoveredPage(
        source_id="acc_v1",
        api_name="acc",
        api_title="ACC",
        doc_version="v1",
        display_name="POST assets:batch-create V2",
        url_path="assets-assets-batch-create-POST-v2",
        cdn_source="assets-batch-create-POST-v2.html",
        portal_url="https://aps.autodesk.com/en/docs/acc/v1/reference/http/",
        breadcrumb=[],
    )
    doc = parse_html_page(page, html)
    assert doc.endpoint is not None
    codes = {c.code: c.description for c in doc.endpoint.status_codes}
    # pinned: acc assets batch-create fixture (parser 2.1.0)
    assert codes["201"] == "Created"
    assert codes["400"] == "Bad Request"
    for code, desc in codes.items():
        assert len(code) == 3 and code.isdigit()
        assert desc and not desc.startswith(code)
    from apiripple.store.db import content_hash_bytes

    # Hash is of raw fixture bytes (LF on Linux CI, CRLF possible on Windows checkouts).
    assert doc.content_hash == content_hash_bytes(html)


def test_semantic_diff_detects_new_field():
    from apiripple.diff.engine import diff_documents
    from apiripple.parse.models import HttpEndpoint, PageDocument, PageKind, Parameter

    prev = PageDocument(
        source_id="acc_v1",
        display_name="Test",
        url_path="x",
        cdn_source="s",
        portal_url="https://example.com/",
        kind=PageKind.HTTP_REFERENCE,
        endpoint=HttpEndpoint(
            method="POST",
            body_parameters=[
                Parameter(name="a", param_type="string", required=True),
            ],
        ),
        content_hash="sha256:1",
    )
    curr = PageDocument(
        source_id="acc_v1",
        display_name="Test",
        url_path="x",
        cdn_source="s",
        portal_url="https://example.com/",
        kind=PageKind.HTTP_REFERENCE,
        endpoint=HttpEndpoint(
            method="POST",
            body_parameters=[
                Parameter(name="a", param_type="string", required=True),
                Parameter(name="b", param_type="string", required=False),
            ],
        ),
        content_hash="sha256:2",
    )
    cs = diff_documents(page_key="k", previous=prev.model_snapshot(), current=curr)
    assert any("body field `b`" in i.message for i in cs.items)
