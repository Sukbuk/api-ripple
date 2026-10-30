from __future__ import annotations

import json

import httpx

from apiripple.sdk.tracker import OPENAPI_REPO, SDK_REPOS, SdkTracker


def test_fetch_openapi_tree_uses_recursive_git_tree(monkeypatch) -> None:
    calls: list[str] = []

    class _Client:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def get(self, url: str, **kwargs):
            calls.append(url)
            if "git/trees/HEAD" in url:
                body = {
                    "tree": [
                        {"path": "acc/openapi.yaml", "type": "blob"},
                        {"path": "readme.md", "type": "blob"},
                    ]
                }
                return httpx.Response(200, content=json.dumps(body).encode())
            return httpx.Response(404)

    monkeypatch.setattr("apiripple.sdk.tracker.httpx.Client", _Client)
    tracker = SdkTracker()
    paths = tracker.fetch_openapi_tree()
    assert any(f"/repos/{OPENAPI_REPO}/git/trees/HEAD" in u for u in calls)
    assert "acc/openapi.yaml" in paths


def test_fetch_recent_releases_falls_back_to_tags(monkeypatch) -> None:
    repo = SDK_REPOS[0]

    class _Client:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def get(self, url: str, **kwargs):
            if "/releases" in url:
                return httpx.Response(404)
            if "/tags" in url:
                return httpx.Response(200, content=json.dumps([{"name": "v1.0.0"}]).encode())
            return httpx.Response(404)

    monkeypatch.setattr("apiripple.sdk.tracker.httpx.Client", _Client)
    tracker = SdkTracker()
    out = tracker.fetch_recent_releases(per_repo=1)
    tags = [r for r in out if r["repo"] == repo]
    assert tags
    assert tags[0]["tag"] == "v1.0.0"


def test_sdk_hook_cannot_reach_hosts_outside_its_list() -> None:
    import pytest

    from apiripple.fetch.policy import FetchPolicyError
    from apiripple.sdk.tracker import _GuardedClient

    with _GuardedClient(timeout=1.0) as client:
        for url in ("https://evil.test/x", "http://127.0.0.1:9/x", "http://169.254.169.254/"):
            with pytest.raises(FetchPolicyError):
                client.get(url)


def test_feed_redirect_to_a_private_host_is_refused(tmp_path) -> None:
    import httpx
    import pytest

    from apiripple.adapters import feed_rss
    from apiripple.config import Settings
    from apiripple.fetch.policy import FetchPolicyError

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "feeds.example.com":
            return httpx.Response(302, headers={"location": "http://127.0.0.1/secret"})
        return httpx.Response(200, text="<rss/>")

    real = httpx.Client
    feed_rss.httpx.Client = lambda **kw: real(transport=httpx.MockTransport(handler), **kw)  # type: ignore[assignment]
    try:
        settings = Settings(config_dir=tmp_path, data_dir=tmp_path, vault_dir=tmp_path)
        import apiripple.fetch.policy as policy

        orig = policy.allowed_fetch_hosts
        policy.allowed_fetch_hosts = lambda _s: {"feeds.example.com"}
        try:
            with pytest.raises(FetchPolicyError):
                feed_rss.fetch_rss_entries("https://feeds.example.com/rss", settings)
        finally:
            policy.allowed_fetch_hosts = orig
    finally:
        feed_rss.httpx.Client = real  # type: ignore[assignment]
