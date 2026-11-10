"""v6 P0.4: inbox rollups."""

from __future__ import annotations

from pathlib import Path

import pytest

from apiripple.intel import inbox, rollup
from apiripple.store.db import Store
from tests.test_a6_intel import detail, seed


@pytest.fixture
def store(tmp_path: Path) -> Store:
    s = Store(tmp_path / "roll.db")
    s.init_schema()
    return s


def test_mass_member_changes_become_one_restructure_row(store: Store) -> None:
    run, key = seed(store)
    for i in range(8):
        store.record_change(
            run,
            key,
            "sdk",
            detail("breaking", f"+ SDK member added {i}", f"m{i}", event="added"),
            source_id="api",
            seq=i,
        )
    for i in range(8):
        store.record_change(
            run,
            key,
            "sdk",
            detail("breaking", f"- SDK member removed {i}", f"r{i}", event="removed"),
            source_id="api",
            seq=100 + i,
        )
    items = inbox.list_inbox(store, limit=200)["items"]
    assert len(items) == 1
    assert items[0].get("rollup") is True
    assert "Restructured" in str(items[0]["detail"].get("message"))


def test_rollup_module_detects_restructure(store: Store) -> None:
    run, key = seed(store)
    raw = []
    for i in range(7):
        raw.append(
            {
                "id": i + 1,
                "run_id": run,
                "page_key": key,
                "technical_risk": "potential_breaking",
                "detail": {"message": f"+ member {i}", "event": "added"},
            }
        )
    rolled = rollup.rollup_items(raw)
    assert len(rolled) == 1
