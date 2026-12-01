"""Page discovery API (ROADMAP §11): flag gate, settings, scan, review."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from apiripple.config import clear_settings_cache, get_settings
from apiripple.path_safety import PATH_MARKER
from apiripple.store.db import Store, content_hash_bytes, page_key, write_raw_snapshot
from apiripple.web.app import app

HOST = "docs.example.com"
START = f"https://{HOST}/guide/start"
HTML = (
    b'<html><body><nav><a href="/guide/install">Install</a></nav>'
    b'<a href="limits">Limits</a><a href="/blog/x">Blog</a></body></html>'
)


@pytest.fixture
def make_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Callable[[bool], contextmanager]:
    @contextmanager
    def _make(flag: bool) -> Iterator[TestClient]:
        data, cfg = tmp_path / "data", tmp_path / "config"
        vault = data / "vault"
        for p in (data, vault, cfg):
            p.mkdir(parents=True, exist_ok=True)
        (vault / PATH_MARKER).write_text("test", encoding="utf-8")
        (cfg / "settings.yaml").write_text(
            f"vault_dir: {vault.as_posix()}\nfeature_discovery: {str(flag).lower()}\n",
            encoding="utf-8",
        )
        (cfg / "sources.yaml").write_text(
            yaml.safe_dump(
                {
                    "toc_base_url": "https://toc.example.com",
                    "page_base_url": "https://pages.example.com",
                    "portal_base_url": "https://portal.example.com/en/docs",
                    "sources": [],
                }
            ),
            encoding="utf-8",
        )
        monkeypatch.setenv("TAS_DATA_DIR", str(data))
        monkeypatch.setenv("TAS_VAULT_DIR", str(vault))
        monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
        monkeypatch.delenv("APIRIPPLE_FEATURE_DISCOVERY", raising=False)
        monkeypatch.delenv("TAS_FEATURE_DISCOVERY", raising=False)
        clear_settings_cache()
        with TestClient(app) as c:
            yield c
        clear_settings_cache()

    return _make


def _seed(client: TestClient) -> dict:
    client.post(
        "/api/registry/domains", json={"id": "docs", "display_name": "Docs", "vault_folder": "Docs"}
    )
    client.post(
        "/api/registry/domains/docs/sources",
        json={
            "id": "site",
            "display_name": "Docs site",
            "adapter": "url_list",
            "vault_subfolder": "site",
            "allowed_hosts": [HOST],
        },
    )
    assert (
        client.post(
            "/api/registry/sources/site/targets", json={"role": "page", "url": START}
        ).status_code
        == 201
    )
    settings = get_settings()
    digest = content_hash_bytes(HTML)
    write_raw_snapshot(settings.raw_html_dir(), digest, HTML)
    Store(settings.db_path()).upsert_page(
        page_key("site", START),
        source_id="site",
        cdn_source=START,
        portal_url=START,
        display_name="Start",
        etag=None,
        last_modified=None,
        content_hash=digest,
        content_changed=True,
    )
    return client.get("/api/registry/domains/docs").json()


def test_every_discovery_route_is_403_when_the_flag_is_off(make_client) -> None:
    with make_client(False) as client:
        dom = _seed(client)
        assert client.get("/api/system/features").json()["discovery"] is False
        for resp in (
            client.get("/api/registry/domains/docs/discovery"),
            client.post("/api/registry/domains/docs/discovery/scan"),
            client.get("/api/registry/domains/docs/candidates"),
            client.post("/api/registry/candidates/review", json={"ids": [1], "action": "dismiss"}),
            client.patch(
                "/api/registry/domains/docs",
                json={"revision": dom["revision"], "discovery": {"enabled": True}},
            ),
        ):
            assert resp.status_code == 403, resp.url
        ok = client.patch(
            "/api/registry/domains/docs", json={"revision": dom["revision"], "description": "x"}
        )
        assert ok.status_code == 200 and ok.json()["discovery"] is None


def test_toggle_scan_and_accept(make_client, monkeypatch: pytest.MonkeyPatch) -> None:
    with make_client(True) as client:
        dom = _seed(client)
        off = client.post("/api/registry/domains/docs/discovery/scan")
        assert off.status_code == 409

        patched = client.patch(
            "/api/registry/domains/docs",
            json={"revision": dom["revision"], "discovery": {"enabled": True}},
        )
        assert patched.status_code == 200
        assert patched.json()["discovery"] == {
            "enabled": True,
            "include_prefixes": [],
            "exclude_prefixes": [],
            "max_new_per_scan": 25,
        }
        stale = client.patch(
            "/api/registry/domains/docs",
            json={"revision": dom["revision"], "discovery": {"enabled": False}},
        )
        assert stale.status_code == 409 and stale.json()["code"] == "STALE_REVISION"

        status = client.get("/api/registry/domains/docs/discovery").json()
        assert status["fence"] == [{"source_id": "site", "host": HOST, "prefix": "/guide/"}]
        assert status["web_sources"] == 1 and status["last_scan"] is None

        report = client.post("/api/registry/domains/docs/discovery/scan").json()
        assert report["new_suggestions"] == 2 and report["out_of_bounds"] == 1
        found = client.get("/api/registry/domains/docs/candidates").json()
        assert [c["url"] for c in found] == [
            f"https://{HOST}/guide/install",
            f"https://{HOST}/guide/limits",
        ]
        assert client.get("/api/registry/domains/docs/discovery").json()["open_count"] == 2

        monkeypatch.setattr("apiripple.web.routers.registry_router.MAX_PAGES", 2)
        full = client.post(
            "/api/registry/candidates/review",
            json={"ids": [c["id"] for c in found], "action": "accept"},
        )
        assert full.status_code == 409
        assert len(client.get("/api/registry/sources/site/targets").json()) == 1

        accepted = client.post(
            "/api/registry/candidates/review", json={"ids": [found[0]["id"]], "action": "accept"}
        )
        assert accepted.status_code == 200 and accepted.json()[0]["status"] == "accepted"
        urls = [t["url"] for t in client.get("/api/registry/sources/site/targets").json()]
        assert urls == [START, f"https://{HOST}/guide/install"]
        dismissed = client.post(
            "/api/registry/candidates/review", json={"ids": [found[1]["id"]], "action": "dismiss"}
        )
        assert dismissed.json()[0]["status"] == "dismissed"
        assert client.get("/api/registry/domains/docs/candidates").json() == []
        history = client.get("/api/registry/domains/docs/candidates?status=dismissed").json()
        assert [c["url"] for c in history] == [f"https://{HOST}/guide/limits"]


def test_bad_settings_are_rejected_without_echoing_input(make_client) -> None:
    with make_client(True) as client:
        dom = _seed(client)
        secret = "not-a-path-secret-value"
        bad = client.patch(
            "/api/registry/domains/docs",
            json={"revision": dom["revision"], "discovery": {"include_prefixes": [secret]}},
        )
        assert bad.status_code == 422 and secret not in bad.text
        too_many = client.patch(
            "/api/registry/domains/docs",
            json={"revision": dom["revision"], "discovery": {"max_new_per_scan": 101}},
        )
        assert too_many.status_code == 422
        unknown = client.patch(
            "/api/registry/domains/docs",
            json={"revision": dom["revision"], "discovery": {"crawl_everything": True}},
        )
        assert unknown.status_code == 422
