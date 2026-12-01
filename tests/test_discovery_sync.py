"""Page discovery after sync (ROADMAP §11): a run notice, nothing fetched outside the listed pages,
and an accepted page's first read stays out of the feed (baseline)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from apiripple.config import Settings, load_sources
from apiripple.pipeline.sync_service import SyncService
from apiripple.registry.importer import import_aps_sources
from apiripple.registry.repo import RegistryRepo
from apiripple.store.db import Store
from tests.helpers.net import Net, workspace

PAGE_A = "https://docs.example.com/guide/a"
PAGE_B = "https://docs.example.com/guide/b"
BLOG = "https://docs.example.com/blog/x"
FILLER = "<p>" + " ".join(["This paragraph gives the page enough readable text."] * 6) + "</p>"


def page(title: str, links: str = "") -> str:
    return (
        f"<html><head><title>{title}</title></head><body><nav>{links}</nav>"
        f"<main><h1>{title}</h1>{FILLER}</main></body></html>"
    )


def _env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flag: bool) -> tuple[Settings, Store]:
    monkeypatch.delenv("APIRIPPLE_FEATURE_DISCOVERY", raising=False)
    monkeypatch.delenv("TAS_FEATURE_DISCOVERY", raising=False)
    settings = workspace(tmp_path, monkeypatch).model_copy(update={"feature_discovery": flag})
    monkeypatch.setattr("apiripple.config.get_settings", lambda: settings)
    store = Store(settings.db_path())
    store.init_schema()
    import_aps_sources(store, load_sources(settings))
    repo = RegistryRepo(store)
    repo.create_source(
        "guides",
        "aps",
        "Guides",
        "url_list",
        "Guides",
        allowed_hosts=["docs.example.com"],
        enabled=True,
    )
    repo.add_target("guides", "page", PAGE_A)
    dom = repo.require_domain("aps")
    repo.update_domain("aps", dom["revision"], {"discovery": {"enabled": True}})
    return settings, store


async def _sync(settings: Settings, net: Net) -> int:
    client = net.client(settings)
    try:
        return await SyncService().run(settings=settings, fetch_client=client)
    finally:
        await client.aclose()


def _last_notices(store: Store) -> list[str]:
    with store.connect() as conn:
        row = conn.execute("SELECT summary_json FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    return json.loads(row["summary_json"]).get("notices", [])


def _all_rows(store: Store) -> int:
    with store.connect() as conn:
        return int(conn.execute("SELECT COUNT(*) FROM changes").fetchone()[0])


def _feed_rows(store: Store) -> list[dict[str, Any]]:
    with store.connect() as conn:
        rows = conn.execute("SELECT * FROM changes WHERE is_baseline = 0").fetchall()
    return [dict(r) for r in rows]


@pytest.mark.asyncio
async def test_sync_suggests_then_accepted_page_is_read_as_baseline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, store = _env(tmp_path, monkeypatch, flag=True)
    net = Net()
    net.serve(
        PAGE_A,
        page("Alpha", '<a href="/guide/b">Beta</a><a href="/blog/x">Blog</a>'),
        ctype="text/html",
    )
    net.serve(PAGE_B, page("Beta", '<a href="/guide/a">Alpha</a>'), ctype="text/html")

    assert await _sync(settings, net) == 0
    assert "Page discovery: 1 new page suggested for review" in _last_notices(store)
    repo = RegistryRepo(store)
    found = repo.list_candidates("aps")
    assert [c["url"] for c in found] == [PAGE_B]
    assert set(net.requests) == {PAGE_A}  # the suggestion itself was never fetched

    repo.review_candidates([found[0]["id"]], "accept", max_targets=100)
    feed_before = len(_feed_rows(store))
    rows_before = _all_rows(store)
    assert await _sync(settings, net) == 0
    assert set(net.requests) == {PAGE_A, PAGE_B}
    assert BLOG not in net.requests
    assert _all_rows(store) > rows_before  # the new page's first read was recorded...
    assert len(_feed_rows(store)) == feed_before  # ...as baseline, outside the feed
    assert repo.list_candidates("aps") == []  # B links back to A, which is tracked


@pytest.mark.asyncio
async def test_flag_off_means_no_scan_after_sync(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings, store = _env(tmp_path, monkeypatch, flag=False)
    net = Net()
    net.serve(PAGE_A, page("Alpha", '<a href="/guide/b">Beta</a>'), ctype="text/html")
    assert await _sync(settings, net) == 0
    assert not any("Page discovery" in n for n in _last_notices(store))
    assert RegistryRepo(store).list_candidates("aps") == []
