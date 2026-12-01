"""Page discovery (ROADMAP §11): fences, filters, caps, memory, and no network."""

from __future__ import annotations

import socket
from pathlib import Path

import httpx
import pytest

from apiripple.config import Settings
from apiripple.discovery.site_links import (
    common_folder,
    derive_fence,
    domain_fence,
    normalize_link,
    scan_domain,
)
from apiripple.registry.repo import ConflictError, RegistryError, RegistryRepo
from apiripple.registry.urls import HostNotAllowedError
from apiripple.store.db import Store, content_hash_bytes, page_key, write_raw_snapshot

HOST = "docs.example.com"
START = f"https://{HOST}/guide/start"
AUTH = f"https://{HOST}/guide/auth"

START_HTML = b"""<html><body>
<nav><a href="/guide/install">Install</a><a href="/guide/install?ref=nav">Install again</a></nav>
<main>
  <a href="limits">Limits</a>
  <a href="https://docs.example.com/guide/auth#tokens">Auth</a>
  <a href="/blog/post">Blog</a>
  <a href="https://other.example.net/guide/x">Elsewhere</a>
  <a href="/guide/manual.pdf">Manual</a>
  <a href="/guide/release-1.0">Release 1.0</a>
  <a href="mailto:help@example.com">Mail</a>
  <a href="http://127.0.0.1/guide/x">Local</a>
  <a href="#top">Top</a>
</main>
<footer><a href="/guide/install">Install</a></footer>
</body></html>"""

AUTH_HTML = b"""<html><body><main>
<a href="/guide/install">Installing</a>
<a href="/guide/internal/notes">Notes</a>
</main></body></html>"""


@pytest.fixture
def env(tmp_path: Path) -> tuple[Store, Settings, RegistryRepo]:
    settings = Settings(config_dir=tmp_path, data_dir=tmp_path, vault_dir=tmp_path)
    store = Store(settings.db_path())
    store.init_schema()
    repo = RegistryRepo(store)
    repo.create_domain("docs", "Docs", "Docs")
    repo.create_source("site", "docs", "Docs site", "url_list", "site", allowed_hosts=[HOST])
    for url, html in ((START, START_HTML), (AUTH, AUTH_HTML)):
        repo.add_target("site", "page", url)
        _track(store, settings, "site", url, html)
    _discovery(repo, enabled=True)
    return store, settings, repo


def _track(store: Store, settings: Settings, source_id: str, url: str, html: bytes) -> None:
    digest = content_hash_bytes(html)
    write_raw_snapshot(settings.raw_html_dir(), digest, html)
    store.upsert_page(
        page_key(source_id, url),
        source_id=source_id,
        cdn_source=url,
        portal_url=url,
        display_name=url,
        etag=None,
        last_modified=None,
        content_hash=digest,
        content_changed=True,
    )


def _discovery(repo: RegistryRepo, **cfg: object) -> None:
    dom = repo.require_domain("docs")
    repo.update_domain("docs", dom["revision"], {"discovery": {**(dom["discovery"] or {}), **cfg}})


def _open(repo: RegistryRepo) -> dict[str, dict]:
    return {c["url"]: c for c in repo.list_candidates("docs")}


def test_common_folder_and_default_fence() -> None:
    assert common_folder(["/docs/a/x", "/docs/b/"]) == "/docs/"
    assert common_folder(["/guide/start"]) == "/guide/"
    assert common_folder(["/a/x", "/b/y"]) == "/"
    fence = derive_fence("site", [START, AUTH])
    assert [(f.host, f.prefix) for f in fence] == [(HOST, "/guide/")]


def test_normalize_link_filters() -> None:
    assert normalize_link("https://docs.example.com/a?b=1#c") == (
        "https://docs.example.com/a",
        "https://docs.example.com/a",
    )
    assert normalize_link("https://docs.example.com/a/file.PDF") is None
    assert normalize_link("https://docs.example.com/a/page.html") is not None
    assert normalize_link("https://docs.example.com/v1.2") is not None
    assert normalize_link("ftp://docs.example.com/a") is None
    assert normalize_link("http://10.0.0.1/a") is None


def test_scan_suggests_only_in_fence_pages_ranked_by_inlinks(env) -> None:
    store, settings, repo = env
    report = scan_domain(store, settings, "docs")
    found = repo.list_candidates("docs")
    urls = [c["url"] for c in found]
    assert urls == [
        f"https://{HOST}/guide/install",
        f"https://{HOST}/guide/internal/notes",
        f"https://{HOST}/guide/limits",
        f"https://{HOST}/guide/release-1.0",
    ]
    install = found[0]
    assert install["inlinks"] == 2 and install["label"] == "Install"
    assert install["source_id"] == "site" and install["seen_from"] == sorted([AUTH, START])
    assert report.pages_scanned == 2 and report.new_suggestions == 4
    assert report.already_known == 1  # the auth page, linked with a fragment
    assert report.out_of_bounds >= 2  # the blog post and the other host
    assert repo.require_domain("docs")["last_scan"]["new_suggestions"] == 4


def test_suggestion_keeps_the_address_the_site_links_to(env) -> None:
    store, settings, repo = env
    html = b'<a href="/guide/folder/">Folder</a><a href="/guide/folder">Folder again</a>'
    page = f"https://{HOST}/guide/start-2"
    repo.add_target("site", "page", page)
    _track(store, settings, "site", page, html)
    scan_domain(store, settings, "docs")
    folder = [c for c in repo.list_candidates("docs") if "folder" in c["url"]]
    assert [(c["url"], c["url_canonical"]) for c in folder] == [
        (f"https://{HOST}/guide/folder/", f"https://{HOST}/guide/folder")
    ]


def test_prefixes_override_and_exclude(env) -> None:
    store, settings, repo = env
    _discovery(repo, include_prefixes=["/blog/", "/guide/"], exclude_prefixes=["/guide/internal/"])
    scan_domain(store, settings, "docs")
    urls = set(_open(repo))
    assert f"https://{HOST}/blog/post" in urls
    assert f"https://{HOST}/guide/internal/notes" not in urls
    assert not any("other.example.net" in u for u in urls)


def test_dismissed_never_returns_and_accept_adds_a_target(env) -> None:
    store, settings, repo = env
    scan_domain(store, settings, "docs")
    by_url = _open(repo)
    limits = by_url[f"https://{HOST}/guide/limits"]
    install = by_url[f"https://{HOST}/guide/install"]
    repo.review_candidates([limits["id"]], "dismiss", max_targets=100)
    accepted = repo.review_candidates([install["id"]], "accept", max_targets=100)
    assert accepted[0]["status"] == "accepted"
    assert install["url"] in {t["url"] for t in repo.list_targets("site")}

    report = scan_domain(store, settings, "docs")
    assert report.new_suggestions == 0
    assert set(_open(repo)) == {
        f"https://{HOST}/guide/internal/notes",
        f"https://{HOST}/guide/release-1.0",
    }
    with pytest.raises(ConflictError):
        repo.review_candidates([limits["id"]], "accept", max_targets=100)


def test_accept_is_all_or_nothing(env) -> None:
    store, settings, repo = env
    scan_domain(store, settings, "docs")
    ids = [c["id"] for c in repo.list_candidates("docs")]
    with pytest.raises(ConflictError):
        repo.review_candidates(ids, "accept", max_targets=3)  # 2 pages + 4 would exceed 3
    assert len(repo.list_candidates("docs")) == 4
    assert len(repo.list_targets("site")) == 2

    repo.create_source("other", "docs", "Other", "url_list", "other", allowed_hosts=["x.example"])
    with pytest.raises(HostNotAllowedError):
        repo.review_candidates(ids[:1], "accept", source_id="other", max_targets=100)
    with pytest.raises(RegistryError):
        repo.review_candidates(ids[:1], "accept", source_id="missing", max_targets=100)
    assert len(repo.list_candidates("docs")) == 4


def test_per_scan_cap_and_open_ceiling(env, tmp_path: Path) -> None:
    store, settings, repo = env
    many = "".join(f'<a href="/guide/p{i:02d}">P{i}</a>' for i in range(30)).encode()
    _track(store, settings, "site", START, b"<html><body>" + many + b"</body></html>")
    _discovery(repo, max_new_per_scan=5)
    first = scan_domain(store, settings, "docs")
    assert first.new_suggestions == 5 and first.open_total == 5
    second = scan_domain(store, settings, "docs")
    assert second.refreshed == 5 and second.new_suggestions == 5 and second.open_total == 10


def test_missing_raw_file_is_reported(env) -> None:
    store, settings, repo = env
    repo.add_target("site", "page", f"https://{HOST}/guide/never-read")
    report = scan_domain(store, settings, "docs")
    assert report.pages_missing_raw == 1 and report.pages_scanned == 2


def test_scan_refused_when_discovery_is_off(env) -> None:
    store, settings, repo = env
    _discovery(repo, enabled=False)
    with pytest.raises(ConflictError):
        scan_domain(store, settings, "docs")
    assert repo.list_candidates("docs") == []


def test_allowed_host_without_tracked_pages_stays_out(env) -> None:
    store, settings, repo = env
    revision = repo.require_source("site")["revision"]
    repo.update_source("site", revision, {"allowed_hosts": [HOST, "example.com"]})
    html = b'<a href="https://api.example.com/guide/x">Sub</a><a href="/guide/y">Y</a>'
    _track(store, settings, "site", START, html)
    scan_domain(store, settings, "docs")
    urls = set(_open(repo))
    assert f"https://{HOST}/guide/y" in urls
    assert "https://api.example.com/guide/x" not in urls  # allowed host, but no tracked page there
    assert [f.source_id for f in domain_fence(repo, "docs")] == ["site"]


def test_scan_makes_no_network_request(env, monkeypatch: pytest.MonkeyPatch) -> None:
    store, settings, _repo = env

    def refuse(*_a: object, **_k: object) -> None:
        raise AssertionError("discovery must not use the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    monkeypatch.setattr(httpx.Client, "send", refuse)
    monkeypatch.setattr(httpx.AsyncClient, "send", refuse)
    report = scan_domain(store, settings, "docs")
    assert report.new_suggestions == 4
