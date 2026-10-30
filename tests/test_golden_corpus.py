from __future__ import annotations

import pytest

from apiripple.fetch.client import FetchClient
from apiripple.fetch.policy import FetchPolicy
from apiripple.pipeline.sync_service import SyncService
from apiripple.store.db import Store
from tests.golden.harness import assert_matches_golden, collect_aps_notes, write_golden
from tests.helpers.corpus_transport import build_corpus_transport
from tests.helpers.golden_env import corpus_settings


@pytest.mark.asyncio
async def test_golden_corpus_vault_output(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
    request: pytest.FixtureRequest,
) -> None:
    settings = corpus_settings(tmp_path, monkeypatch)
    transport = build_corpus_transport()
    client = FetchClient(
        user_agent=settings.user_agent,
        policy=FetchPolicy.unrestricted_for_tests(),
        max_concurrency=4,
        requests_per_second=200.0,
        max_retries=0,
        transport=transport,
    )
    try:
        code = await SyncService().run(settings=settings, fetch_client=client)
        assert code == 0
        notes = collect_aps_notes(settings.resolved_vault_dir())
        assert len(notes) >= 6
        if request.config.getoption("--update-golden"):
            write_golden(notes)
        else:
            assert_matches_golden(notes)
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_golden_corpus_second_run_304_stable(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = corpus_settings(tmp_path, monkeypatch)
    transport = build_corpus_transport()
    client = FetchClient(
        user_agent=settings.user_agent,
        policy=FetchPolicy.unrestricted_for_tests(),
        max_concurrency=4,
        requests_per_second=200.0,
        max_retries=0,
        transport=transport,
    )
    svc = SyncService()
    try:
        assert await svc.run(settings=settings, fetch_client=client) == 0
        first = collect_aps_notes(settings.resolved_vault_dir())
        assert await svc.run(settings=settings, fetch_client=client) == 0
        second = collect_aps_notes(settings.resolved_vault_dir())
        assert second == first
        store = Store(settings.db_path())
        with store.connect() as conn:
            n = conn.execute("SELECT COUNT(*) AS c FROM page_versions").fetchone()["c"]
        assert n == len(first)
    finally:
        await client.aclose()
