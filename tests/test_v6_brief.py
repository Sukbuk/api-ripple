"""v6 PR4: customer brief engine."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from apiripple.intel import customers as cust
from apiripple.intel import insight
from apiripple.intel.digest import build_tiered_digest
from apiripple.render.markdown import render_digest_markdown
from apiripple.store.db import Store
from tests.test_a6_intel import detail, seed


@pytest.fixture
def store(tmp_path: Path) -> Store:
    s = Store(tmp_path / "state.db")
    s.init_schema()
    return s


def test_prepare_customer_brief_groups_and_cites(store: Store) -> None:
    run, key = seed(store, name="GET /v1/widgets", source="widgets")
    cid_row = store.record_change(
        run,
        key,
        "status",
        detail("breaking", "status 410 removed"),
        source_id="widgets",
    )
    assert cid_row is not None
    customer = cust.create_customer(
        store,
        "Widget customer",
        source_ids=["widgets"],
        manifest={"page_keys": [key]},
    )
    text = insight.prepare_customer_brief(
        store, customer["id"], since_iso="2000-01-01T00:00:00+00:00"
    )
    assert "Widget customer" in text
    assert "widgets" in text
    assert f"change #{cid_row}" in text
    assert "https://docs.example.test" in text


def test_humanize_change_line_avoids_new_page_discovered_dup(store: Store) -> None:
    from apiripple.intel.tiers import humanize_change_line

    _, key = seed(store, name="Widget overview")
    line = humanize_change_line(
        {
            "page_key": key,
            "display_name": "Widget overview",
            "technical_risk": "unknown",
            "detail": detail("docs", "New page discovered"),
        }
    )
    assert "New page discovered" not in line
    assert "Widget overview" in line


def test_tiered_digest_markdown_skips_raw_engine_strings(store: Store) -> None:
    run, key = seed(store)
    store.record_change(
        run,
        key,
        "prose",
        detail("docs", "! prose section #root changed"),
        source_id="api",
    )
    tiered = build_tiered_digest(store, run)
    md = render_digest_markdown(date.today(), run, tiered, {"releases": [], "openapi_changes": []})
    assert "## Summary" in md
    assert "prose section #root" not in md


def test_prepare_customer_brief_empty_window(store: Store) -> None:
    customer = cust.create_customer(store, "Quiet", source_ids=["none"])
    text = insight.prepare_customer_brief(
        store, customer["id"], since_iso="2099-01-01T00:00:00+00:00"
    )
    assert "No material changes" in text
