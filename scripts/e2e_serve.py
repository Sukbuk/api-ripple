#!/usr/bin/env python3
"""Start apiripple API on a hermetic workspace for Playwright (stdout: READY <url>)."""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import sys
import tempfile
from pathlib import Path

import uvicorn
import yaml

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_VAULT = ROOT / "tests" / "golden" / "vault"


def _prepare_workspace(base: Path) -> None:
    from apiripple.path_safety import PATH_MARKER

    config = base / "config"
    data = base / "data"
    vault = data / "vault"
    staging = data / "staging"
    for path in (config, data, vault, staging):
        path.mkdir(parents=True, exist_ok=True)
    for path in (data, vault, staging):
        (path / PATH_MARKER).write_text("e2e", encoding="utf-8")
    if GOLDEN_VAULT.is_dir():
        for child in GOLDEN_VAULT.iterdir():
            dest = vault / child.name
            if child.is_dir():
                shutil.copytree(child, dest, dirs_exist_ok=True)
            else:
                shutil.copy2(child, dest)
    sources = {
        "toc_base_url": "https://developer.doc.config.autodesk.com/bPlouYTd",
        "page_base_url": "https://developer.doc.autodesk.com/bPlouYTd",
        "portal_base_url": "https://aps.autodesk.com/en/docs",
        "sources": [],
    }
    (config / "sources.yaml").write_text(yaml.safe_dump(sources), encoding="utf-8")
    (config / "settings.yaml").write_text(
        f"vault_dir: {vault.as_posix()}\n"
        f"data_dir: {data.as_posix()}\n"
        f"staging_dir: {staging.as_posix()}\n"
        "feature_graph: true\n"
        "feature_neo4j: false\n",
        encoding="utf-8",
    )


def _serve_fixture_cdn() -> None:
    """Answer every outbound fetch from the golden corpus, so journeys can add and sync a source
    against `https://cdn.example.com/...` with no network. Test server only."""
    import json

    import httpx

    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root))
    from tests.golden.harness import load_manifest

    manifest = load_manifest()
    tests_root = root / "tests"
    pages = {
        suffix: (tests_root / rel).read_bytes()
        for suffix, rel in manifest["html_by_cdn_suffix"].items()
    }
    toc = json.loads((tests_root / manifest["sources"][0]["toc"]).read_text(encoding="utf-8"))

    spec = (tests_root / "fixtures" / "openapi" / "items.yaml").read_bytes()

    async def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/openapi.yaml"):
            return httpx.Response(200, content=spec, headers={"etag": 'W/"spec"'})
        if path.endswith(".json"):
            return httpx.Response(200, content=json.dumps(toc).encode("utf-8"))
        for suffix, body in pages.items():
            if path.endswith(suffix):
                return httpx.Response(200, content=body, headers={"etag": 'W/"e2e"'})
        return httpx.Response(404, text="not in the fixture corpus")

    from apiripple.fetch.client import FetchClient
    from apiripple.fetch.policy import FetchPolicy

    original = FetchClient.__init__

    def patched(self, **kwargs):  # type: ignore[no-untyped-def]
        kwargs["transport"] = httpx.MockTransport(handler)
        kwargs["policy"] = FetchPolicy.unrestricted_for_tests()
        original(self, **kwargs)

    FetchClient.__init__ = patched  # type: ignore[method-assign]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()

    host = args.host
    port = args.port
    if port == 0:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind((host, 0))
            port = sock.getsockname()[1]

    if port == 8765:
        print("Refusing to bind e2e server on port 8765", file=sys.stderr)
        raise SystemExit(1)

    workspace = Path(tempfile.mkdtemp(prefix="apiripple-e2e-"))
    _prepare_workspace(workspace)
    config = workspace / "config"
    data = workspace / "data"
    vault = data / "vault"
    staging = data / "staging"

    os.environ["APIRIPPLE_CONFIG_DIR"] = str(config)
    os.environ["APIRIPPLE_DATA_DIR"] = str(data)
    os.environ["APIRIPPLE_VAULT_DIR"] = str(vault)
    os.environ["APIRIPPLE_STAGING_DIR"] = str(staging)
    os.environ["APIRIPPLE_UI_BIND_HOST"] = host
    os.environ["APIRIPPLE_DISABLE_API_AUTH"] = "1"
    os.environ["APIRIPPLE_TEST_ALLOW_HOSTS"] = "testserver,127.0.0.1,localhost"

    from apiripple.config import clear_settings_cache

    clear_settings_cache()
    _serve_fixture_cdn()
    print(f"READY http://{host}:{port}", flush=True)
    uvicorn.run("apiripple.web.app:app", host=host, port=port, log_level="warning")


if __name__ == "__main__":
    main()
