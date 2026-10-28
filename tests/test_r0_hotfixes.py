from __future__ import annotations

import asyncio
from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from apiripple.config import clear_settings_cache, get_settings
from apiripple.graph import neo4j_store
from apiripple.parse.models import PageDocument, PageKind
from apiripple.vault.emit import merge_managed_vault
from apiripple.web.app import app
from apiripple.web.event_bus import HEARTBEAT_SSE, EventBus, JobEvent, event_bus


def test_model_snapshot_includes_prose_markdown() -> None:
    doc = PageDocument(
        source_id="acc_v1",
        api_name="acc",
        api_title="ACC",
        display_name="Guide",
        url_path="/guide",
        kind=PageKind.GUIDE,
        breadcrumb=["Guide"],
        portal_url="https://example.com/",
        cdn_source="c",
        content_hash="h",
        endpoint=None,
        prose_markdown="# Hello",
    )
    snap = doc.model_snapshot()
    assert snap["prose_markdown"] == "# Hello"
    assert "prose_html" not in snap


def test_merge_managed_vault_scoped_aps_and_append_changes(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    staging = tmp_path / "staging"
    vault.mkdir()
    staging.mkdir()

    (vault / "APS" / "API A" / "keep.md").parent.mkdir(parents=True)
    (vault / "APS" / "API A" / "keep.md").write_text("stay", encoding="utf-8")
    (vault / "APS" / "API B" / "old.md").parent.mkdir(parents=True)
    (vault / "APS" / "API B" / "old.md").write_text("gone", encoding="utf-8")
    (vault / "_Changes" / "2026-01-01 Digest.md").parent.mkdir(parents=True)
    (vault / "_Changes" / "2026-01-01 Digest.md").write_text("history", encoding="utf-8")

    (staging / "APS" / "API B" / "new.md").parent.mkdir(parents=True)
    (staging / "APS" / "API B" / "new.md").write_text("fresh", encoding="utf-8")
    (staging / "_Changes" / "2026-01-02 Digest.md").parent.mkdir(parents=True)
    (staging / "_Changes" / "2026-01-02 Digest.md").write_text("new run", encoding="utf-8")

    merge_managed_vault(staging, vault, aps_subdirs={"API B"})

    assert (vault / "APS" / "API A" / "keep.md").read_text(encoding="utf-8") == "stay"
    assert not (vault / "APS" / "API B" / "old.md").exists()
    assert (vault / "APS" / "API B" / "new.md").read_text(encoding="utf-8") == "fresh"
    assert (vault / "_Changes" / "2026-01-01 Digest.md").read_text(encoding="utf-8") == "history"
    assert (vault / "_Changes" / "2026-02 Digest.md").exists() is False
    assert (vault / "_Changes" / "2026-01-02 Digest.md").read_text(encoding="utf-8") == "new run"


def test_event_bus_skips_replay_when_last_id_empty() -> None:
    assert event_bus.replay_after("") == []
    assert event_bus.replay_after(None) == []


def test_event_bus_subscription_survives_heartbeats() -> None:
    async def run() -> list[str]:
        bus = EventBus()
        stream = bus.subscribe(replay_after=None, heartbeat_s=0.01)
        lines = [await stream.__anext__(), await stream.__anext__()]
        await bus.publish(JobEvent("job_started", 7, {}))
        while (line := await stream.__anext__()) == HEARTBEAT_SSE:
            pass
        lines.append(line)
        await stream.aclose()
        return lines

    lines = asyncio.run(run())
    assert lines[:2] == [HEARTBEAT_SSE, HEARTBEAT_SSE]
    assert "event: job_started" in lines[2]


def test_neo4j_driver_not_closed_after_health(monkeypatch) -> None:
    closed = False

    class _Driver:
        def session(self, database=None):
            return _SessionCtx()

        def close(self):
            nonlocal closed
            closed = True

        def __enter__(self):
            return self

        def __exit__(self, *_a):
            self.close()
            return None

    class _SessionCtx:
        def __enter__(self):
            return _Session()

        def __exit__(self, *_a):
            return None

    class _Session:
        def run(self, _q):
            return _Result()

    class _Result:
        def single(self):
            return {"n": 1, "c": 0}

    monkeypatch.setattr(neo4j_store, "_cached_driver", None)
    monkeypatch.setattr(neo4j_store, "_cached_driver_key", None)
    monkeypatch.setattr(
        neo4j_store,
        "_driver",
        lambda _s: _Driver(),
    )
    monkeypatch.setenv("TAS_NEO4J_PASSWORD", "secret")
    neo4j_store.neo4j_health()
    neo4j_store.neo4j_health()
    assert not closed


def test_source_ids_with_dots_and_hyphens_allowed(tmp_path: Path, monkeypatch) -> None:
    cfg = tmp_path / "config"
    cfg.mkdir()
    (cfg / "sources.yaml").write_text(
        yaml.safe_dump(
            {
                "toc_base_url": "https://example.com",
                "page_base_url": "https://example.com",
                "portal_base_url": "https://example.com",
                "sources": [{"id": "dx-sdk-beta_v7.2.0", "title": "SDK", "enabled": True}],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("TAS_DATA_DIR", str(tmp_path / "data"))
    clear_settings_cache()

    with TestClient(app) as client:
        r = client.post(
            "/api/sources",
            json={"id": "design-automation_v3", "title": "Automation", "enabled": False},
        )
        assert r.status_code == 200


def test_schedule_rejects_invalid_cron(tmp_path: Path, monkeypatch) -> None:
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    clear_settings_cache()
    with TestClient(app) as client:
        r = client.put(
            "/api/schedule",
            json={"mode": "cron", "cron": "not a cron", "enabled": False, "interval_minutes": 60},
        )
        assert r.status_code == 400
