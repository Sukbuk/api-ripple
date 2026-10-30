from __future__ import annotations

from pathlib import Path

from apiripple.discovery.toc import DiscoveredPage
from apiripple.identity.page_id import assign_page_ids, compute_page_id
from apiripple.parse.models import PageDocument, PageKind
from apiripple.pipeline.normalize import normalized_document_hash
from apiripple.store.db import Store


def test_compute_page_id_from_chain() -> None:
    page = DiscoveredPage(
        source_id="acc_v1",
        api_name="acc",
        api_title="ACC",
        doc_version="v1",
        display_name="POST batch",
        url_path="assets-assets-batch-create-POST-v2",
        cdn_source="build-1/acc/v1/reference/http/x.html",
        portal_url="https://aps.autodesk.com/en/docs/acc/v1/reference/http/x/",
        url_path_chain=["acc", "reference", "http", "assets-assets-batch-create-POST-v2"],
    )
    assert compute_page_id(page) == "acc_v1:acc/reference/http/assets-assets-batch-create-POST-v2"


def test_assign_page_ids_disambiguates() -> None:
    base = DiscoveredPage(
        source_id="s",
        api_name="a",
        api_title="A",
        doc_version="v1",
        display_name="d",
        url_path="same",
        cdn_source="a.html",
        portal_url="https://example.com/",
        url_path_chain=["same"],
    )
    other = DiscoveredPage(
        source_id="s",
        api_name="a",
        api_title="A",
        doc_version="v1",
        display_name="d2",
        url_path="same",
        cdn_source="b.html",
        portal_url="https://example.com/",
        url_path_chain=["same"],
    )
    ids = assign_page_ids([base, other])
    assert ids["a.html"] == "s:same"
    assert ids["b.html"] == "s:same@1"


def test_normalized_hash_ignores_cdn_build_slug() -> None:
    common = {
        "source_id": "acc_v1",
        "display_name": "Test",
        "url_path": "x",
        "portal_url": "https://example.com/",
        "kind": PageKind.GUIDE,
        "content_hash": "sha256:a",
    }
    doc1 = PageDocument(
        **common,
        cdn_source="acs-api-documentation-main-111/acc/v1/x.html",
    )
    doc2 = PageDocument(
        **{**common, "content_hash": "sha256:b"},
        cdn_source="acs-api-documentation-main-999/acc/v1/x.html",
    )
    assert normalized_document_hash(doc1) == normalized_document_hash(doc2)


def test_record_page_version_dedupes(tmp_path: Path) -> None:
    store = Store(tmp_path / "t.db")
    store.init_schema()
    run_id = store.start_run()
    doc = PageDocument(
        source_id="acc_v1",
        display_name="G",
        url_path="guide",
        cdn_source="c",
        portal_url="https://example.com/",
        kind=PageKind.GUIDE,
        content_hash="sha256:1",
        prose_markdown="# Hi",
    )
    v1 = store.record_page_version(
        page_id="acc_v1:guide",
        page_key="pk1",
        source_id="acc_v1",
        content_hash="sha256:1",
        parser_version="2.0.0",
        model_json=doc.model_dump(mode="json"),
        normalized_hash="norm1",
        run_id=run_id,
        markdown="# Hi",
        render_version="2.0.0",
        note_path="APS/ACC/Guide.md",
        kind="guide",
    )
    assert v1 is not None
    v2 = store.record_page_version(
        page_id="acc_v1:guide",
        page_key="pk1",
        source_id="acc_v1",
        content_hash="sha256:1",
        parser_version="2.0.0",
        model_json=doc.model_dump(mode="json"),
        normalized_hash="norm1",
        run_id=run_id,
        markdown="# Hi",
        render_version="2.0.0",
        note_path="APS/ACC/Guide.md",
        kind="guide",
    )
    assert v2 is None
    ver = store.get_page_version("acc_v1:guide")
    assert ver is not None
    assert ver["version_no"] == 1


def test_record_page_version_reuses_registry_by_page_key(tmp_path: Path) -> None:
    """Avoid UNIQUE(page_key) when page_id computation changes for the same CDN page."""
    store = Store(tmp_path / "t.db")
    store.init_schema()
    run_id = store.start_run()
    doc = PageDocument(
        source_id="acc_v1",
        display_name="G",
        url_path="guide",
        cdn_source="c",
        portal_url="https://example.com/",
        kind=PageKind.GUIDE,
        content_hash="sha256:1",
        prose_markdown="# Hi",
    )
    store.record_page_version(
        page_id="acc_v1:old/path",
        page_key="pk-stable",
        source_id="acc_v1",
        content_hash="sha256:1",
        parser_version="2.0.0",
        model_json=doc.model_dump(mode="json"),
        normalized_hash="norm1",
        run_id=run_id,
        markdown="# Hi",
        render_version="2.0.0",
        note_path="APS/ACC/Guide.md",
        kind="guide",
    )
    v2 = store.record_page_version(
        page_id="acc_v1:acc/reference/http/guide",
        page_key="pk-stable",
        source_id="acc_v1",
        content_hash="sha256:2",
        parser_version="2.0.0",
        model_json={**doc.model_dump(mode="json"), "content_hash": "sha256:2"},
        normalized_hash="norm2",
        run_id=run_id,
        markdown="# Hi v2",
        render_version="2.0.0",
        note_path="APS/ACC/Guide.md",
        kind="guide",
    )
    assert v2 is not None
    ver = store.get_page_version("acc_v1:old/path")
    assert ver is not None
    assert ver["version_no"] == 2


def test_record_page_version_handles_insert_race_on_page_key(tmp_path: Path) -> None:
    store = Store(tmp_path / "t.db")
    store.init_schema()
    run_id = store.start_run()
    doc = PageDocument(
        source_id="acc_v1",
        display_name="G",
        url_path="guide",
        cdn_source="c",
        portal_url="https://example.com/",
        kind=PageKind.GUIDE,
        content_hash="sha256:1",
        prose_markdown="# Hi",
    )
    common = {
        "page_key": "pk-race",
        "source_id": "acc_v1",
        "content_hash": "sha256:1",
        "parser_version": "2.0.0",
        "model_json": doc.model_dump(mode="json"),
        "normalized_hash": "norm1",
        "run_id": run_id,
        "markdown": "# Hi",
        "render_version": "2.0.0",
        "note_path": "APS/ACC/Guide.md",
        "kind": "guide",
    }
    store.record_page_version(page_id="acc_v1:a", **common)
    store.record_page_version(
        page_id="acc_v1:b",
        **{**common, "normalized_hash": "norm2", "content_hash": "sha256:2", "markdown": "# v2"},
    )
    with store.connect() as conn:
        n = conn.execute(
            "SELECT COUNT(*) AS n FROM page_registry WHERE page_key = ?", ("pk-race",)
        ).fetchone()["n"]
    assert n == 1
