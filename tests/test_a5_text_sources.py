"""A5: the url_list and feed connectors, and the rule that text can never be 'breaking'."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from apiripple.config import Settings, load_sources
from apiripple.parse.feed import FeedError, parse_feed
from apiripple.pipeline.sync_service import SyncService
from apiripple.registry.importer import import_aps_sources
from apiripple.registry.repo import RegistryRepo
from apiripple.store.db import Store
from tests.helpers.net import Net, workspace

PAGE_A = "https://docs.example.com/guide/a"
PAGE_B = "https://docs.example.com/guide/b"
FEED_URL = "https://blog.example.com/releases.atom"


def page(title: str, body: str, extra: str = "") -> str:
    padding = (
        "<p>"
        + " ".join(["This paragraph is here so the page has enough readable text."] * 6)
        + "</p>"
    )
    return (
        f"<html><head><title>{title} | Docs</title></head><body>{extra}<nav>Menu Home About</nav>"
        f"<main><h1>{title}</h1>{body}{padding}</main><footer>Copyright</footer>"
        "<script>window.track()</script></body></html>"
    )


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Settings, Net, Store]:
    settings = workspace(tmp_path, monkeypatch)
    store = Store(settings.db_path())
    store.init_schema()
    import_aps_sources(store, load_sources(settings))
    return settings, Net(), store


def add_source(
    store: Store, source_id: str, adapter: str, role: str, urls: list[str], **config: Any
) -> None:
    repo = RegistryRepo(store)
    repo.create_source(
        source_id,
        "aps",
        source_id.replace("_", " ").title(),
        adapter,
        source_id.replace("_", " ").title(),
        adapter_config=config,
        allowed_hosts=sorted({u.split("/")[2] for u in urls}),
        enabled=True,
    )
    for url in urls:
        repo.add_target(source_id, role, url)


async def sync(settings: Settings, net: Net, **kw: Any) -> int:
    client = net.client(settings)
    try:
        return await SyncService().run(settings=settings, fetch_client=client, **kw)
    finally:
        await client.aclose()


def changes(store: Store) -> list[dict[str, Any]]:
    with store.connect() as conn:
        rows = conn.execute("SELECT change_type, detail_json FROM changes ORDER BY id").fetchall()
    return [{"category": r["change_type"], **json.loads(r["detail_json"])} for r in rows]


def summary(store: Store) -> dict[str, Any]:
    with store.connect() as conn:
        row = conn.execute(
            "SELECT status, summary_json FROM runs ORDER BY id DESC LIMIT 1"
        ).fetchone()
    return {"status": row["status"], **json.loads(row["summary_json"])}


def notes(settings: Settings, folder: str) -> dict[str, str]:
    root = settings.resolved_vault_dir() / "APS" / folder
    return (
        {p.name: p.read_text(encoding="utf-8") for p in root.rglob("*.md")} if root.is_dir() else {}
    )


# -- url_list ------------------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_exactly_the_listed_pages_become_notes_and_nothing_else_is_fetched(env) -> None:
    settings, net, store = env
    add_source(store, "guides", "url_list", "page", [PAGE_A, PAGE_B])
    net.serve(PAGE_A, page("Alpha guide", "<p>Alpha text.</p>"), ctype="text/html")
    net.serve(PAGE_B, page("Beta guide", "<ul><li>one</li><li>two</li></ul>"), ctype="text/html")
    assert await sync(settings, net) == 0
    found = notes(settings, "Guides")
    assert sorted(found) == ["Alpha guide.md", "Beta guide.md"]
    assert (
        "Alpha text." in found["Alpha guide.md"]
        and "Menu Home About" not in found["Alpha guide.md"]
    )
    assert (
        "window.track" not in found["Alpha guide.md"] and "Copyright" not in found["Alpha guide.md"]
    )
    assert sorted(set(net.requests)) == [PAGE_A, PAGE_B]  # no crawling, no extra hosts


@pytest.mark.asyncio
async def test_a_text_change_is_never_labelled_breaking_even_when_it_sounds_like_one(env) -> None:
    settings, net, store = env
    add_source(store, "guides", "url_list", "page", [PAGE_A])
    net.serve(
        PAGE_A,
        page("Alpha guide", "<h2>Endpoints</h2><p>GET /v1/items is available.</p>"),
        ctype="text/html",
    )
    await sync(settings, net)
    start = len(changes(store))
    net.serve(
        PAGE_A,
        page(
            "Alpha guide",
            "<h2>Endpoints</h2><p>BREAKING: GET /v1/items was removed and the name parameter is now required.</p>"  # noqa: E501
            "<h2>Migration</h2><p>Use /v2/items.</p>",
        ),
        ctype="text/html",
    )
    await sync(settings, net)
    new = changes(store)[start:]
    assert new, "the edit should be recorded"
    assert {c["severity"] for c in new} == {"docs"}
    assert {c["detector"] for c in new} == {"text@1"}


@pytest.mark.asyncio
async def test_boilerplate_can_be_removed_with_a_visible_setting(env) -> None:
    settings, net, store = env
    add_source(
        store, "guides", "url_list", "page", [PAGE_A], ignore_selectors=[".cookie-banner", "[[bad"]
    )
    net.serve(
        PAGE_A,
        page(
            "Alpha guide",
            "<p>Real content.</p>",
            extra='<div class="cookie-banner">Accept all cookies</div>',
        ),
        ctype="text/html",
    )
    assert await sync(settings, net) == 0  # an invalid selector does not stop the run
    text = notes(settings, "Guides")["Alpha guide.md"]
    assert "Real content." in text and "Accept all cookies" not in text


@pytest.mark.asyncio
async def test_a_page_built_by_javascript_is_flagged_not_trusted(env) -> None:
    settings, net, store = env
    add_source(store, "guides", "url_list", "page", [PAGE_A])
    net.serve(
        PAGE_A,
        '<html><head><title>App</title></head><body><div id="root"></div>'
        '<script src="/bundle.js"></script></body></html>',
        ctype="text/html",
    )
    assert await sync(settings, net) == 0
    run = summary(store)
    assert any("JavaScript" in n and PAGE_A in n for n in run["notices"])


@pytest.mark.asyncio
async def test_one_unreachable_page_does_not_hide_the_others(env) -> None:
    settings, net, store = env
    add_source(store, "guides", "url_list", "page", [PAGE_A, PAGE_B])
    net.serve(PAGE_A, page("Alpha guide", "<p>Alpha text.</p>"), ctype="text/html")
    net.serve(PAGE_B, "gone", status=500)
    await sync(settings, net)
    run = summary(store)
    assert run["status"] in ("failed", "partial")
    assert run["published"] is False  # below the success threshold: nothing is written


# -- feed -------------------------------------------------------------------------------------------  # noqa: E501

RSS = """<?xml version="1.0"?><rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
<channel><title>Release notes</title>{items}</channel></rss>"""
ITEM = "<item><title>{t}</title><link>https://blog.example.com/{n}</link><guid>{n}</guid><pubDate>Mon, 26 Oct 2026 10:00:00 GMT</pubDate><description>{d}</description></item>"  # noqa: E501
ATOM = """<?xml version="1.0" encoding="utf-8"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Releases</title>{entries}</feed>"""
ENTRY = '<entry><id>tag:x,{n}</id><title>{t}</title><updated>2026-10-26T10:00:00Z</updated><link rel="alternate" href="https://blog.example.com/{n}"/><content type="html">{c}</content></entry>'  # noqa: E501


def rss(*items: tuple[str, str, str]) -> str:
    return RSS.format(items="".join(ITEM.format(n=n, t=t, d=d) for n, t, d in items))


def test_rss_and_atom_entries_are_read_with_their_text() -> None:
    feed = parse_feed(
        rss(("1", "v1.0", "&lt;p&gt;First &lt;b&gt;release&lt;/b&gt;&lt;/p&gt;")).encode()
    )
    assert feed.title == "Release notes" and feed.entries[0].title == "v1.0"
    assert "First **release**" in feed.entries[0].body_markdown
    assert feed.entries[0].published.startswith("2026-10-26T10:00:00")
    atom = parse_feed(
        ATOM.format(entries=ENTRY.format(n="a", t="v2", c="&lt;p&gt;Two&lt;/p&gt;")).encode()
    )
    assert (
        atom.entries[0].link == "https://blog.example.com/a"
        and "Two" in atom.entries[0].body_markdown
    )


def test_a_feed_with_a_doctype_or_entities_is_refused() -> None:
    bomb = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><rss><channel><title>&a;</title></channel></rss>'  # noqa: E501
    with pytest.raises(FeedError, match="DOCTYPE"):
        parse_feed(bomb)
    with pytest.raises(FeedError, match="not valid XML"):
        parse_feed(b"<rss><channel>")
    with pytest.raises(FeedError, match="not an RSS or Atom"):
        parse_feed(b"<html><body>hello</body></html>")
    with pytest.raises(FeedError, match="larger than"):
        parse_feed(b"x" * (5 * 1024 * 1024 + 1))


@pytest.mark.asyncio
async def test_each_entry_is_a_changelog_note_and_an_edit_is_a_docs_change(env) -> None:
    settings, net, store = env
    add_source(store, "releases", "feed", "feed", [FEED_URL])
    net.serve(FEED_URL, rss(("1", "v1.0", "First"), ("2", "v1.1", "Second")))
    assert await sync(settings, net) == 0
    assert sorted(notes(settings, "Releases")) == ["v1.0.md", "v1.1.md"]
    start = len(changes(store))
    net.serve(
        FEED_URL, rss(("1", "v1.0", "First, now with a security fix"), ("2", "v1.1", "Second"))
    )
    await sync(settings, net)
    new = changes(store)[start:]
    assert new and {c["severity"] for c in new} == {"docs"}


@pytest.mark.asyncio
async def test_an_entry_that_scrolls_out_of_the_feed_is_never_archived(env) -> None:
    settings, net, store = env
    add_source(store, "releases", "feed", "feed", [FEED_URL])
    net.serve(FEED_URL, rss(("1", "v1.0", "First"), ("2", "v1.1", "Second")))
    await sync(settings, net)
    for n in (3, 4, 5):  # the window keeps sliding: v1.0 and v1.1 are long gone from the feed
        net.serve(FEED_URL, rss((str(n), f"v2.{n}", "Later")))
        assert await sync(settings, net) == 0
    found = notes(settings, "Releases")
    assert {"v1.0.md", "v1.1.md", "v2.3.md", "v2.4.md", "v2.5.md"} <= set(found)
    assert not (settings.resolved_vault_dir() / "_Archive").exists()
    assert all(v is None for v in store.source_page_states("releases").values())


@pytest.mark.asyncio
async def test_an_unchanged_feed_is_answered_304_and_keeps_every_note(env) -> None:
    settings, net, store = env
    add_source(store, "releases", "feed", "feed", [FEED_URL])
    net.serve(FEED_URL, rss(("1", "v1.0", "First")))
    await sync(settings, net)
    assert await sync(settings, net) == 0
    assert sorted(notes(settings, "Releases")) == ["v1.0.md"]
    assert summary(store)["status"] == "success"


@pytest.mark.asyncio
async def test_a_hostile_feed_fails_the_run_and_writes_nothing(env) -> None:
    settings, net, store = env
    add_source(store, "releases", "feed", "feed", [FEED_URL])
    net.serve(FEED_URL, b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><rss><channel/></rss>')
    assert await sync(settings, net) == 1
    run = summary(store)
    assert run["status"] == "failed" and any("DOCTYPE" in e for e in run["errors"])
    assert notes(settings, "Releases") == {}
