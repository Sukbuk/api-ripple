from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

import httpx

from apiripple.brand import user_agent
from apiripple.fetch.policy import FetchPolicy

# The APS SDK hook may only talk to these hosts (v4 A3: opt-in APS hook, same SSRF boundary).
SDK_HOSTS = ("api.github.com", "raw.githubusercontent.com", "github.com", "registry.npmjs.org")
_POLICY = FetchPolicy.for_hosts(SDK_HOSTS)


class _GuardedClient:
    """``httpx.Client`` that checks the fetch policy before every request. No redirects."""

    def __init__(self, **kwargs: Any) -> None:
        self._client = httpx.Client(**kwargs)  # httpx does not follow redirects by default

    def __enter__(self) -> _GuardedClient:
        self._client.__enter__()
        return self

    def __exit__(self, *exc: object) -> None:
        self._client.__exit__(*exc)

    def get(self, url: str, **kwargs: Any) -> httpx.Response:
        _POLICY.check(url)
        return self._client.get(url, **kwargs)



OPENAPI_REPO = "autodesk-platform-services/aps-sdk-openapi"
SDK_REPOS = [
    "autodesk-platform-services/aps-sdk-node",
    "autodesk-platform-services/aps-sdk-net",
    "autodesk-platform-services/aps-sdk-python",
]


@dataclass
class SdkTracker:
    github_token: str | None = None
    openapi_dir: str = (
        "https://api.github.com/repos/autodesk-platform-services/aps-sdk-openapi/contents"
    )

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/vnd.github+json", "User-Agent": user_agent()}
        if self.github_token:
            headers["Authorization"] = f"Bearer {self.github_token}"
        return headers

    def fetch_recent_releases(self, per_repo: int = 3) -> list[dict[str, str]]:
        releases: list[dict[str, str]] = []
        with _GuardedClient(timeout=30.0, headers=self._headers()) as client:
            for repo in SDK_REPOS:
                url = f"https://api.github.com/repos/{repo}/releases?per_page={per_repo}"
                resp = client.get(url)
                items: list[dict[str, Any]] = []
                if resp.status_code == 200:
                    items = resp.json()
                else:
                    tags_url = f"https://api.github.com/repos/{repo}/tags?per_page={per_repo}"
                    tags_resp = client.get(tags_url)
                    if tags_resp.status_code == 200:
                        items = [
                            {
                                "tag_name": t.get("name", ""),
                                "published_at": "",
                                "html_url": f"https://github.com/{repo}/releases/tag/{t.get('name', '')}",  # noqa: E501
                            }
                            for t in tags_resp.json()
                        ]
                for item in items:
                    releases.append(
                        {
                            "repo": repo,
                            "tag": item.get("tag_name", ""),
                            "published_at": item.get("published_at", ""),
                            "url": item.get("html_url", ""),
                        }
                    )
        return releases

    def fetch_openapi_tree(self) -> list[str]:
        """List OpenAPI spec paths via recursive git tree (not shallow /contents)."""
        tree_url = f"https://api.github.com/repos/{OPENAPI_REPO}/git/trees/HEAD?recursive=1"
        with _GuardedClient(timeout=60.0, headers=self._headers()) as client:
            resp = client.get(tree_url)
            if resp.status_code != 200:
                resp = client.get(self.openapi_dir)
                if resp.status_code != 200:
                    return []
                return [item["path"] for item in resp.json() if item.get("type") == "file"]
            tree = resp.json().get("tree") or []
            return [item["path"] for item in tree if item.get("type") == "blob"]

    def fetch_package_versions(self) -> list[dict[str, str]]:
        packages = {
            "npm": "@aps_sdk/authentication",
        }
        results: list[dict[str, str]] = []
        with _GuardedClient(timeout=30.0, headers=self._headers()) as client:
            for ecosystem, name in packages.items():
                if ecosystem == "npm":
                    url = f"https://registry.npmjs.org/{name}/latest"
                    resp = client.get(url, headers={"Accept": "application/json"})
                    if resp.status_code != 200:
                        continue
                    data = resp.json()
                    results.append(
                        {
                            "ecosystem": ecosystem,
                            "name": name,
                            "version": data.get("version", ""),
                        }
                    )
        return results

    def summarize_openapi_changes(
        self,
        previous_paths: dict[str, str] | None,
        current_paths: dict[str, str],
    ) -> list[dict[str, str]]:
        previous_paths = previous_paths or {}
        changes: list[dict[str, str]] = []
        for path, digest in current_paths.items():
            if path not in previous_paths:
                changes.append({"path": path, "summary": "new OpenAPI file"})
            elif previous_paths[path] != digest:
                changes.append({"path": path, "summary": "OpenAPI content changed"})
        for path in sorted(set(previous_paths) - set(current_paths)):
            changes.append({"path": path, "summary": "OpenAPI file removed"})
        return changes


def digest_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_openapi_state(path: Any) -> dict[str, str]:
    from pathlib import Path

    p = Path(path)
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def save_openapi_state(path: Any, state: dict[str, str]) -> None:
    from pathlib import Path

    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, indent=2), encoding="utf-8")


def fetch_openapi_file_digests(tracker: SdkTracker) -> dict[str, str]:
    digests: dict[str, str] = {}
    with _GuardedClient(timeout=60.0, headers=tracker._headers()) as client:
        for rel_path in tracker.fetch_openapi_tree():
            if not rel_path.endswith((".yaml", ".yml", ".json")):
                continue
            url = f"https://raw.githubusercontent.com/{OPENAPI_REPO}/main/{rel_path}"
            resp = client.get(url)
            if resp.status_code == 200:
                digests[rel_path] = digest_text(resp.text)
    return digests
