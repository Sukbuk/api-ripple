from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from apiripple.discovery.toc import DiscoveredPage
from apiripple.identity.page_id import compute_page_id
from apiripple.parse.html_parser import parse_html_page
from apiripple.pipeline.normalize import normalized_document_hash
from apiripple.pipeline.version import persist_page_version
from apiripple.store.db import Store

FIXTURE = Path(__file__).parent / "fixtures" / "assets-batch-create.html"


@pytest.fixture
def sample_page() -> DiscoveredPage:
    return DiscoveredPage(
        source_id="acc_v1",
        api_name="acc",
        api_title="ACC",
        doc_version="v1",
        display_name="POST assets:batch-create V2",
        url_path="assets-assets-batch-create-POST-v2",
        cdn_source="acs-acs-api-documentation-main-52/acc/v1/reference/http/assets/assets-batch-create-POST-v2.html",
        portal_url="https://aps.autodesk.com/en/docs/acc/v1/reference/http/assets-assets-batch-create-POST-v2/",
        breadcrumb=["API Reference", "HTTP Specification", "Assets", "POST assets:batch-create V2"],
        url_path_chain=[
            "acc",
            "reference",
            "http",
            "assets",
            "assets-batch-create-POST-v2",
        ],
    )


def test_golden_parse_then_304_version_stable(tmp_path: Path, sample_page: DiscoveredPage) -> None:
    """Simulate sync then CDN slug change with identical bytes → one page_version."""
    html = FIXTURE.read_bytes()
    store = Store(tmp_path / "t.db")
    store.init_schema()
    run1 = store.start_run()
    run2 = store.start_run()

    doc1 = parse_html_page(sample_page, html)
    pid = compute_page_id(sample_page)
    key = "legacy-key"
    md = "# note"
    v1 = persist_page_version(
        store,
        page_id=pid,
        page_key=key,
        source_id=sample_page.source_id,
        doc=doc1,
        run_id=run1,
        markdown=md,
        note_path="APS/ACC/x.md",
    )
    assert v1 is not None

    slug_b = sample_page.cdn_source.replace("main-52", "main-99")
    page_b = replace(sample_page, cdn_source=slug_b)
    doc2 = parse_html_page(page_b, html)
    assert normalized_document_hash(doc1) == normalized_document_hash(doc2)

    v2 = persist_page_version(
        store,
        page_id=pid,
        page_key=key,
        source_id=sample_page.source_id,
        doc=doc2,
        run_id=run2,
        markdown=md,
        note_path="APS/ACC/x.md",
    )
    assert v2 is None
    assert store.get_page_version(pid)["version_no"] == 1
