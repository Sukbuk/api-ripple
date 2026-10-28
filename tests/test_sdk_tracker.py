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
