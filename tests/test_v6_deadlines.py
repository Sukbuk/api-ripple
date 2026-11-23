"""v6 PR4: deadline extraction and feeds."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apiripple.config import Settings, clear_settings_cache
from apiripple.intel import deadlines
from apiripple.store.db import Store
from apiripple.web.app import app
from tests.test_a6_intel import seed


@pytest.fixture
def store(tmp_path: Path) -> Store:
    s = Store(tmp_path / "state.db")
    s.init_schema()
    return s


def test_extract_deadline_from_change_message(store: Store) -> None:
    run, key = seed(store)
    store.record_change(
        run,
        key,
        "prose",
        {"message": "This API is deprecated and will be removed on 2027-06-15", "severity": "docs"},
        source_id="api",
    )
    hits = deadlines.list_deadlines(store)
    assert hits and hits[0]["date"] == "2027-06-15"


def test_deadlines_api_and_ics(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    run, key = seed(store)
    store.record_change(
        run,
        key,
        "prose",
        {"message": "Sunset on 15 March 2028 for this endpoint", "severity": "docs"},
        source_id="api",
    )
    monkeypatch.setenv("TAS_DATA_DIR", str(store.db_path.parent))
    monkeypatch.setenv("APIRIPPLE_FEATURE_EXPERIMENTAL", "1")
    clear_settings_cache()
    Settings(_env_file=None)
    client = TestClient(app)
    data = client.get("/api/deadlines").json()
    assert data["items"]
    ics = client.get("/api/deadlines.ics")
    assert ics.status_code == 200
    assert "BEGIN:VCALENDAR" in ics.text
