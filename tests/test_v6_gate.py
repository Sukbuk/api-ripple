"""v6 Phase 1 exit gate: upstream-only inbox after second sync."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from apiripple.config import Settings, clear_settings_cache
from apiripple.fetch.client import FetchClient
from apiripple.fetch.policy import FetchPolicy
from apiripple.intel import inbox
from apiripple.path_safety import PATH_MARKER
from apiripple.run import run_sync
from apiripple.store.db import Store
from tests.helpers.aps_mock_transport import aps_mock_transport
from tests.test_a6_intel import seed

FIXTURE_HTML = Path(__file__).parent / "fixtures" / "assets-batch-create.html"
FIXTURE_TOC = Path(__file__).parent / "fixtures" / "toc" / "mini_acc_v1.json"
SOURCE_ID = "mini_acc_v1"
CDN_BASE = "https://cdn.example.com/bPlouYTd"


def _mark_owned(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    (path / PATH_MARKER).write_text("test", encoding="utf-8")


def _setup_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    cfg = tmp_path / "config"
    cfg.mkdir()
    data = tmp_path / "data"
    vault = data / "vault"
    staging = data / "staging"
    _mark_owned(data)
    _mark_owned(vault)
    _mark_owned(staging)
    (cfg / "sources.yaml").write_text(
        yaml.safe_dump(
            {
                "toc_base_url": CDN_BASE,
                "page_base_url": CDN_BASE,
                "portal_base_url": "https://aps.autodesk.com/en/docs",
                "sources": [{"id": SOURCE_ID, "title": "ACC", "enabled": True}],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    clear_settings_cache()
    settings = Settings(
        config_dir=cfg,
        data_dir=data,
        vault_dir=vault,
        staging_dir=staging,
        graph_rebuild_after_run=False,
        max_concurrency=2,
        requests_per_second=100.0,
        max_retries=0,
    )
    monkeypatch.setattr("apiripple.config.get_settings", lambda: settings)
    return settings


@pytest.fixture
def store(tmp_path: Path) -> Store:
    s = Store(tmp_path / "gate.db")
    s.init_schema()
    return s


@pytest.mark.asyncio
async def test_second_sync_leaves_small_upstream_inbox_and_version_links(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _setup_env(tmp_path, monkeypatch)
    html = FIXTURE_HTML.read_bytes()
    toc = json.loads(FIXTURE_TOC.read_text(encoding="utf-8"))
    transport = aps_mock_transport(
        toc_by_source={SOURCE_ID: toc},
        page_html=html,
        page_cdn_suffix="assets-batch-create-POST-v2.html",
    )
    client = FetchClient(
        user_agent=settings.user_agent,
        policy=FetchPolicy.unrestricted_for_tests(),
        max_concurrency=2,
        requests_per_second=100.0,
        max_retries=0,
        transport=transport,
    )
    try:
        ok = await run_sync(
            settings=settings, source_filter=[SOURCE_ID], fetch_client=client
        )
        assert ok == 0
        ok = await run_sync(
            settings=settings, source_filter=[SOURCE_ID], fetch_client=client
        )
        assert ok == 0
        db = Store(settings.db_path())
        with db.connect() as conn:
            linked = conn.execute(
                "SELECT COUNT(*) AS n FROM changes WHERE after_version_id IS NOT NULL"
            ).fetchone()["n"]
        assert linked >= 1
        assert inbox.list_inbox(db, limit=500)["total"] <= 5
        with db.connect() as conn:
            row = conn.execute(
                "SELECT config_json FROM runs ORDER BY id DESC LIMIT 1"
            ).fetchone()
        snap = json.loads(row["config_json"])
        assert snap["pipeline"]["parser_version"]
        assert snap["source"]["adapter_version"]
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_parser_bump_on_stored_docs_does_not_grow_feed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = _setup_env(tmp_path, monkeypatch)
    html = FIXTURE_HTML.read_bytes()
    toc = json.loads(FIXTURE_TOC.read_text(encoding="utf-8"))
    transport = aps_mock_transport(
        toc_by_source={SOURCE_ID: toc},
        page_html=html,
        page_cdn_suffix="assets-batch-create-POST-v2.html",
    )
    client = FetchClient(
        user_agent=settings.user_agent,
        policy=FetchPolicy.unrestricted_for_tests(),
        max_concurrency=2,
        requests_per_second=100.0,
        max_retries=0,
        transport=transport,
    )
    try:
        sync = dict(settings=settings, source_filter=[SOURCE_ID], fetch_client=client)
        assert await run_sync(**sync) == 0
        db = Store(settings.db_path())
        open_before = inbox.list_inbox(db, limit=500)["total"]
        with db.connect() as conn:
            conn.execute("UPDATE documents SET parser_version = '1.0.0'")
        assert await run_sync(**sync) == 0
        assert inbox.list_inbox(db, limit=500)["total"] == open_before
    finally:
        await client.aclose()


def test_reparse_does_not_grow_open_inbox(store: Store) -> None:
    run, key = seed(store)
    open_before = inbox.list_inbox(store)["total"]
    for _ in range(5):
        store.record_change(
            run,
            key,
            "status",
            {"message": "tool row", "origin": "tool", "severity": "docs"},
            source_id="api",
        )
    assert inbox.list_inbox(store)["total"] == open_before
