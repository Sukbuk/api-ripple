"""A0.1: ``documents`` and ``page_versions`` are the only store of parsed pages."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from apiripple.parse.models import PageDocument, PageKind
from apiripple.pipeline.preflight import LegacyDocumentsError, require_documents_for_known_pages
from apiripple.store.db import Store

SOURCE_DIR = Path(__file__).parents[1] / "source" / "apiripple"


def _doc(prose: str = "# Hi") -> PageDocument:
    return PageDocument(
        source_id="acc_v1",
        display_name="G",
        url_path="guide",
        cdn_source="c",
        portal_url="https://example.com/",
        kind=PageKind.GUIDE,
        content_hash="sha256:1",
        prose_markdown=prose,
    )


def _record(
    store: Store, doc: PageDocument, *, page_id="acc_v1:guide", page_key="pk1", norm="n1"
) -> None:
    run_id = store.start_run()
    store.upsert_page(
        page_key,
        source_id=doc.source_id,
        cdn_source=doc.cdn_source,
        portal_url=doc.portal_url,
        display_name=doc.display_name,
        etag=None,
        last_modified=None,
        content_hash=doc.content_hash,
        content_changed=True,
        page_id=page_id,
    )
    store.record_page_version(
        page_id=page_id,
        page_key=page_key,
        source_id=doc.source_id,
        content_hash=doc.content_hash,
        parser_version="2.0.0",
        model_json=doc.model_dump(mode="json"),
        normalized_hash=norm,
        run_id=run_id,
        markdown="# Hi",
        render_version="2.0.0",
        note_path="APS/ACC/Guide.md",
        kind="guide",
    )


@pytest.fixture
def store(tmp_path: Path) -> Store:
    s = Store(tmp_path / "t.db")
    s.init_schema()
    return s


def test_current_document_by_page_id_and_key(store: Store) -> None:
    _record(store, _doc())
    by_id = store.current_document(page_id="acc_v1:guide")
    by_key = store.current_document(page_key="pk1")
    assert by_id is not None and by_id == by_key
    assert by_id["prose_markdown"] == "# Hi"
    assert store.current_document(page_id="nope") is None
    assert store.current_document() is None


def test_current_document_follows_newest_version(store: Store) -> None:
    _record(store, _doc())
    newer = _doc("# Changed")
    newer.content_hash = "sha256:2"
    _record(store, newer, norm="n2")
    current = store.current_document(page_id="acc_v1:guide")
    assert current is not None and current["prose_markdown"] == "# Changed"


def test_list_current_documents_one_row_per_page(store: Store) -> None:
    _record(store, _doc())
    second = _doc()
    second.url_path = "other"
    second.content_hash = "sha256:9"
    _record(store, second, page_id="acc_v1:other", page_key="pk2", norm="n9")
    rows = dict(store.list_current_documents())
    assert set(rows) == {"pk1", "pk2"}
    assert rows["pk2"]["url_path"] == "other"


def test_page_with_only_a_snapshot_is_reported_and_refused(store: Store) -> None:
    doc = _doc()
    store.upsert_page(
        "pk-legacy",
        source_id="acc_v1",
        cdn_source="c",
        portal_url="https://example.com/",
        display_name="G",
        etag=None,
        last_modified=None,
        content_hash="sha256:1",
        content_changed=True,
        page_id="acc_v1:legacy",
    )
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO snapshots (page_key, content_hash, model_json, created_at)"
            " VALUES (?,?,?,?)",
            ("pk-legacy", "sha256:1", json.dumps(doc.model_snapshot()), "2026-01-01T00:00:00Z"),
        )
    assert store.pages_missing_document() == ["pk-legacy"]
    with pytest.raises(LegacyDocumentsError, match="migrate v2"):
        require_documents_for_known_pages(store)


def test_stale_cdn_build_row_sharing_a_page_id_is_not_missing(store: Store) -> None:
    """Older CDN builds leave extra ``pages`` rows with the live page's ``page_id``."""
    doc = _doc()
    _record(store, doc)
    old_build = "pk-old-build"
    store.upsert_page(
        old_build,
        source_id="acc_v1",
        cdn_source="old-build/c",
        portal_url="https://example.com/",
        display_name="G",
        etag=None,
        last_modified=None,
        content_hash="sha256:0",
        content_changed=True,
        page_id="acc_v1:guide",
    )
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO snapshots (page_key, content_hash, model_json, created_at)"
            " VALUES (?,?,?,?)",
            (old_build, "sha256:0", json.dumps(doc.model_snapshot()), "2026-01-01T00:00:00Z"),
        )
    assert store.pages_missing_document() == []
    assert (
        store.current_document(page_key=old_build) is None
    )  # falls back to page_id in the pipeline


def test_fresh_database_passes_preflight(store: Store) -> None:
    require_documents_for_known_pages(store)
    _record(store, _doc())
    require_documents_for_known_pages(store)


def test_snapshot_api_is_gone_from_source() -> None:
    """Exit criterion: no snapshot reads or writes remain in the source tree."""
    pattern = re.compile(r"latest_snapshot|save_snapshot|list_latest_snapshots|previous_snapshot")
    hits = [
        str(p.relative_to(SOURCE_DIR))
        for p in SOURCE_DIR.rglob("*.py")
        if pattern.search(p.read_text(encoding="utf-8"))
    ]
    assert hits == []
