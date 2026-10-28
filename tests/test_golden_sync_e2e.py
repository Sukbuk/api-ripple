from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from apiripple.config import Settings, clear_settings_cache
from apiripple.fetch.client import FetchClient
from apiripple.fetch.policy import FetchPolicy
from apiripple.path_safety import PATH_MARKER
from apiripple.run import run_sync
from apiripple.store.db import Store
from tests.helpers.aps_mock_transport import aps_mock_transport

FIXTURE_HTML = Path(__file__).parent / "fixtures" / "assets-batch-create.html"
FIXTURE_TOC = Path(__file__).parent / "fixtures" / "toc" / "mini_acc_v1.json"
CDN_SUFFIX = "assets-batch-create-POST-v2.html"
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

    toc = json.loads(FIXTURE_TOC.read_text(encoding="utf-8"))
    (cfg / "sources.yaml").write_text(
        yaml.safe_dump(
            {
                "toc_base_url": CDN_BASE,
                "page_base_url": CDN_BASE,
                "portal_base_url": "https://aps.autodesk.com/en/docs",
                "sources": [
                    {
                        "id": SOURCE_ID,
                        "title": "Autodesk Construction Cloud APIs",
                        "enabled": True,
                    },
                ],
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


@pytest.mark.asyncio
async def test_sync_twice_all_304_preserves_vault_note(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = _setup_env(tmp_path, monkeypatch)
    html = FIXTURE_HTML.read_bytes()
    toc = json.loads(FIXTURE_TOC.read_text(encoding="utf-8"))
    transport = aps_mock_transport(
        toc_by_source={SOURCE_ID: toc},
        page_html=html,
        page_cdn_suffix=CDN_SUFFIX,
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
        code1 = await run_sync(
            settings=settings,
            source_filter=[SOURCE_ID],
            fetch_client=client,
        )
        assert code1 == 0

        vault_notes = list(settings.resolved_vault_dir().rglob("*.md"))
        vault_notes = [p for p in vault_notes if "APS" in p.parts]
        assert vault_notes, "expected at least one APS note after first sync"
        first_body = vault_notes[0].read_text(encoding="utf-8")
        assert "POST" in first_body or "assets" in first_body.lower()
        assert len(first_body.strip()) > 200

        code2 = await run_sync(
            settings=settings,
            source_filter=[SOURCE_ID],
            fetch_client=client,
        )
        assert code2 == 0

        second_body = vault_notes[0].read_text(encoding="utf-8")
        assert second_body == first_body

        store = Store(settings.db_path())
        with store.connect() as conn:
            versions = conn.execute(
                "SELECT COUNT(*) AS n FROM page_versions WHERE page_id LIKE ?",
                (f"{SOURCE_ID}:%",),
            ).fetchone()["n"]
        assert versions == 1
    finally:
        await client.aclose()
