from __future__ import annotations

import time
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from apiripple.config import clear_settings_cache, get_settings
from apiripple.store.db import Store, utc_now_iso
from apiripple.web.app import app
from apiripple.web.event_bus import JobEvent, event_bus
from apiripple.web.progress import ProgressReporter


def test_job_logs_and_phases(tmp_path: Path, monkeypatch) -> None:
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    clear_settings_cache()
    store = Store(get_settings().db_path())
    store.init_schema()
    job_id = store.create_job("export", {"format": "graphml"})

    import asyncio

    loop = asyncio.new_event_loop()
    token = __import__("threading").Event()
    reporter = ProgressReporter(
        job_id=job_id,
        store=store,
        loop=loop,
        bus=event_bus,
        cancel_event=token,
        throttle_s=0,
    )
    reporter.phase("collect", index=0, count=2, total=10, unit="entities")
    reporter.advance(5, message="half")
    reporter.log("info", "collecting")
    logs = store.list_job_logs(job_id)
    assert len(logs) == 1
    job = store.get_job(job_id)
    assert job["phase_key"] == "collect"
    assert job["progress"]["done"] == 5
    loop.close()


def test_replace_graph_preserves_first_seen(tmp_path: Path) -> None:
    db = tmp_path / "state.db"
    store = Store(db)
    store.init_schema()
    store.upsert_entity(
        "Api:abc",
        entity_type="Api",
        label="A",
        page_key=None,
        props={"name": "a"},
    )
    with store.connect() as conn:
        first_seen = conn.execute(
            "SELECT first_seen FROM entities WHERE id = 'Api:abc'"
        ).fetchone()["first_seen"]
    store.replace_graph(
        [("Api:abc", "Api", "A", None, {"name": "a"})],
        [],
    )
    with store.connect() as conn:
        row = conn.execute("SELECT first_seen FROM entities WHERE id = 'Api:abc'").fetchone()
    assert row["first_seen"] == first_seen


def test_sse_replay_buffer() -> None:
    import asyncio

    async def _run() -> None:
        await event_bus.publish(JobEvent("job_queued", 1, {"kind": "sync"}))
        await event_bus.publish(JobEvent("job_started", 1, {}))

    asyncio.run(_run())
    replay = event_bus.replay_after(f"{event_bus.boot_epoch}:0")
    assert len(replay) >= 2
    assert any("event: job_queued" in line for line in replay)


def test_cancel_terminal_returns_409(tmp_path: Path, monkeypatch) -> None:
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    clear_settings_cache()
    store = Store(get_settings().db_path())
    store.init_schema()
    job_id = store.create_job("sync", {})
    store.update_job(job_id, status="completed", finished_at=utc_now_iso())

    with TestClient(app) as client:
        r = client.post(f"/api/jobs/{job_id}/cancel")
        assert r.status_code == 409


def test_graph_rebuild_enqueues_job(tmp_path: Path, monkeypatch) -> None:
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    clear_settings_cache()

    with patch("apiripple.web.jobs._execute_job", lambda *_a, **_k: None):
        with TestClient(app) as client:
            r = client.post("/api/graph/rebuild")
            assert r.status_code == 201
            assert r.json()["status"] == "queued"
