from __future__ import annotations

import asyncio
from pathlib import Path

from apiripple.migrate.verify import vault_quality_scan
from apiripple.render.obsidian import rewrite_obsidian_prose, sanitize_tag_component
from apiripple.store.compact import compact_database
from apiripple.store.db import Store
from apiripple.web.event_bus import EventBus, JobEvent


def test_snapshot_not_in_replay_ring() -> None:
    bus = EventBus()
    bus.snapshot_sse({"id": 1, "status": "running"})
    bus.snapshot_sse({"id": 2, "status": "running"})
    assert bus.replay_after("") == []

    async def publish() -> None:
        await bus.publish(JobEvent("job_started", 1, {}))

    asyncio.run(publish())
    replay = bus.replay_after(f"{bus.boot_epoch}:0")
    assert len(replay) == 1
    assert "event: job_started" in replay[0]
    assert all("event: snapshot" not in line for line in replay)


def test_replay_respects_boot_epoch() -> None:
    bus = EventBus()

    async def publish() -> str:
        await bus.publish(JobEvent("job_queued", 1, {}))
        assert bus._ring[-1][0] is not None
        return bus._ring[-1][0]

    event_id = asyncio.run(publish())
    assert bus.replay_after("deadbeef:1") == []
    assert len(bus.replay_after(event_id)) == 0
    assert len(bus.replay_after(f"{bus.boot_epoch}:0")) == 1


def test_rewrite_portal_and_relative_links() -> None:
    md = "[Doc](/en/docs/acc/v1) and ![diagram](foo.png)"
    out = rewrite_obsidian_prose(
        md,
        portal_base_url="https://aps.autodesk.com",
        page_base_url="https://cdn.example.com",
        portal_url="https://aps.autodesk.com/en/docs/acc/v1/page/",
    )
    assert "https://aps.autodesk.com/en/docs/acc/v1" in out
    assert "![diagram](https://" in out


def test_rewrite_portal_avoids_doubled_en_docs_prefix() -> None:
    md = "[Overview](/en/docs/acc/v1/overview/)"
    out = rewrite_obsidian_prose(
        md,
        portal_base_url="https://aps.autodesk.com/en/docs",
        page_base_url="https://cdn.example.com",
        portal_url="https://aps.autodesk.com/en/docs/acc/v1/page/",
    )
    assert "/en/docs/en/docs" not in out
    assert "https://aps.autodesk.com/en/docs/acc/v1/overview/" in out


def test_sanitize_tag_replaces_dots() -> None:
    assert sanitize_tag_component("dx-sdk-beta_v7.2.0") == "dx-sdk-beta_v7-2-0"


def test_compact_drops_snapshots_when_documents_exist(tmp_path: Path) -> None:
    store = Store(tmp_path / "state.db")
    store.init_schema()
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO documents (content_hash, parser_version, model_json, normalized_hash, created_at) "  # noqa: E501
            "VALUES ('h1', '1', '{}', 'nh', '2026-01-01')"
        )
        conn.execute(
            "INSERT INTO snapshots (page_key, content_hash, model_json, created_at) "
            "VALUES ('k1', 'h', '{}', '2026-01-01')"
        )
    report = compact_database(store)
    assert report["snapshots_dropped"] is True
    with store.connect() as conn:
        n = conn.execute("SELECT COUNT(*) AS n FROM snapshots").fetchone()["n"]
    assert n == 0


def test_golden_vault_quality_scan() -> None:
    vault = Path(__file__).parent / "golden" / "vault"
    if not vault.is_dir():
        return
    scan = vault_quality_scan(vault)
    assert scan["root_relative_links"] == 0
    assert scan["relative_images"] == 0
