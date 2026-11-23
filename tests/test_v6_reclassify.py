"""T2: feed backlog reclassify dry-run and apply."""

from __future__ import annotations

from pathlib import Path

import pytest

from apiripple.intel import inbox, reclassify
from apiripple.store.db import Store
from tests.test_a6_intel import detail, seed


@pytest.fixture
def store(tmp_path: Path) -> Store:
    s = Store(tmp_path / "state.db")
    s.init_schema()
    return s


def test_reclassify_dry_run_counts_prose_without_evidence(store: Store) -> None:
    run, key = seed(store)
    d = detail(
        "docs",
        "! prose section #root changed",
        "#root",
        before=None,
        after=None,
    )
    store.record_change(run, key, "prose", d, source_id="api")
    report = reclassify.reclassify(store, dry_run=True)
    assert report.flagged.get("prose_without_evidence", 0) >= 1
    assert report.after_visible < report.before_visible


def test_reclassify_apply_flags_prose_and_hides_from_inbox(store: Store) -> None:
    run, key = seed(store)
    d = detail("breaking", "Real upstream change", "endpoint")
    store.record_change(run, key, "endpoint", d, source_id="api")
    noisy = detail(
        "docs",
        "! prose section #root changed",
        "#root",
        before=None,
        after=None,
    )
    store.record_change(run, key, "prose", noisy, source_id="api", seq=1)
    assert inbox.list_inbox(store, require_evidence=False)["total"] == 2

    report = reclassify.reclassify(store, dry_run=False, backup=False)
    assert report.after_visible == 1
    assert inbox.list_inbox(store, require_evidence=False)["total"] == 1
