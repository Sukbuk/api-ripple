from __future__ import annotations

import pytest

from apiripple.config import Settings, clear_settings_cache
from apiripple.fetch.client import FetchClient
from apiripple.fetch.policy import FetchPolicy
from apiripple.path_safety import PATH_MARKER
from apiripple.run import run_sync
from apiripple.sources.scope import SourceScope
from tests.helpers.corpus_transport import build_corpus_transport
from tests.helpers.golden_env import corpus_settings


def _mark_owned(path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    (path / PATH_MARKER).write_text("test", encoding="utf-8")


@pytest.mark.asyncio
async def test_subtree_scope_sync_only_touches_in_scope(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings = corpus_settings(tmp_path, monkeypatch)
    _mark_owned(settings.resolved_data_dir())
    _mark_owned(settings.resolved_vault_dir())
    _mark_owned(settings.resolved_staging_dir())

    transport = build_corpus_transport()
    client = FetchClient(
        user_agent=settings.user_agent,
        policy=FetchPolicy.unrestricted_for_tests(),
        max_concurrency=4,
        requests_per_second=200.0,
        max_retries=0,
        transport=transport,
    )
    vault = settings.resolved_vault_dir()
    other_marker = vault / "APS" / "Data Exchange GraphQL" / "_user_preserved.md"
    other_marker.parent.mkdir(parents=True, exist_ok=True)
    other_marker.write_text("# keep\n", encoding="utf-8")

    scope = SourceScope(
        mode="subtree",
        include_prefixes=["acc/reference/http"],
    )
    try:
        code = await run_sync(
            settings=settings,
            source_filter=["golden_acc"],
            sync_scope=scope,
            fetch_client=client,
        )
        assert code == 0
        assert other_marker.read_text(encoding="utf-8") == "# keep\n"
        http_notes = list((vault / "APS" / "Autodesk Construction Cloud APIs").rglob("*.md"))
        assert http_notes, "expected HTTP notes under scoped ACC tree"
    finally:
        await client.aclose()
