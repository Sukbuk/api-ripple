"""v6 PR6: optional Claude AI endpoints."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml
from fastapi.testclient import TestClient

from apiripple.ai.client import AnthropicClient
from apiripple.config import clear_settings_cache
from apiripple.path_safety import PATH_MARKER
from apiripple.store.db import Store
from apiripple.web.app import app
from tests.test_a6_intel import detail, seed

FAKE_CLI = Path(__file__).resolve().parent / "fixtures" / "fake_claude_cli.py"


def _fake_claude_wrapper(tmp_path: Path) -> Path:
    """Executable shim around fake_claude_cli.py (`.cmd` on Windows, shell on Unix)."""
    if sys.platform == "win32":
        wrapper = tmp_path / "claude_fake.cmd"
        wrapper.write_text(
            f'@echo off\n"{sys.executable}" "{FAKE_CLI.as_posix()}" %*\n',
            encoding="utf-8",
        )
        return wrapper
    wrapper = tmp_path / "claude_fake.sh"
    wrapper.write_text(
        f'#!/bin/sh\nexec "{sys.executable}" "{FAKE_CLI}" "$@"\n',
        encoding="utf-8",
    )
    wrapper.chmod(0o755)
    return wrapper


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    data, cfg = tmp_path / "data", tmp_path / "config"
    vault = data / "vault"
    for p in (data, vault, cfg):
        p.mkdir(parents=True)
    (vault / PATH_MARKER).write_text("test", encoding="utf-8")
    (cfg / "settings.yaml").write_text(
        yaml.safe_dump(
            {
                "vault_dir": vault.as_posix(),
                "feature_ai": True,
                "ai_provider": "off",
                "ai_disclosure_acknowledged": True,
            }
        ),
        encoding="utf-8",
    )
    (cfg / "sources.yaml").write_text(
        yaml.safe_dump(
            {
                "toc_base_url": "https://toc.example.com",
                "page_base_url": "https://pages.example.com",
                "portal_base_url": "https://portal.example.com",
                "sources": [],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    monkeypatch.setattr(
        "apiripple.ai.providers.factory.probe_claude_cli",
        lambda *a, **k: {"available": False, "path": None, "version": None},
    )
    clear_settings_cache()
    return TestClient(app)


def _write_settings(client: TestClient, **extra: object) -> None:
    from apiripple.config import get_settings

    path = get_settings().resolved_config_dir() / "settings.yaml"
    current = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    current.update(extra)
    path.write_text(yaml.safe_dump(current), encoding="utf-8")
    clear_settings_cache()


def test_ai_status_without_provider(client: TestClient) -> None:
    res = client.get("/api/ai/status")
    assert res.status_code == 200
    body = res.json()
    assert body["feature_ai"] is True
    assert body.get("provider_resolved") is None
    assert body["available"] is False


def test_draft_brief_requires_provider(client: TestClient, tmp_path: Path) -> None:
    store = Store(tmp_path / "data" / "state.db")
    store.init_schema()
    run, key = seed(store, name="GET /widgets")
    cid = store.record_change(run, key, "status", detail("breaking", "removed"), source_id="api")
    assert cid is not None
    res = client.post("/api/ai/draft-brief", json={"change_ids": [cid]})
    assert res.status_code == 503


def test_draft_brief_mocked_anthropic(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APIRIPPLE_ANTHROPIC_API_KEY", "sk-test")
    _write_settings(client, ai_provider="anthropic_api")
    clear_settings_cache()
    store = Store(tmp_path / "data" / "state.db")
    store.init_schema()
    run, key = seed(store, name="GET /widgets")
    cid = store.record_change(run, key, "status", detail("breaking", "removed"), source_id="api")
    assert cid is not None

    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content.decode())
        return httpx.Response(
            200,
            json={
                "model": "claude-sonnet-4-20250514",
                "content": [{"type": "text", "text": "Summary for the team."}],
                "usage": {"input_tokens": 10, "output_tokens": 20},
            },
        )

    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(
        "apiripple.ai.providers.factory.AnthropicApiProvider",
        lambda *a, **k: AnthropicClient(api_key="sk-test", transport=transport),
    )

    res = client.post("/api/ai/draft-brief", json={"change_ids": [cid], "title": "Weekly"})
    assert res.status_code == 200
    body = res.json()
    assert body["generated_draft"] is True
    assert "Summary for the team" in body["markdown"]
    assert "## Source evidence" in body["markdown"]
    assert "Observed" in captured["body"]["messages"][0]["content"]


def test_draft_brief_fake_claude_cli(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wrapper = _fake_claude_wrapper(tmp_path)
    monkeypatch.setenv("APIRIPPLE_CLAUDE_CLI", str(wrapper))

    def probe(explicit: str | None = None) -> dict[str, Any]:
        return {"available": True, "path": str(wrapper), "version": "fake-claude 1.0"}

    monkeypatch.setattr("apiripple.ai.providers.factory.probe_claude_cli", probe)
    _write_settings(client, ai_provider="claude_cli", claude_cli_path="")
    clear_settings_cache()
    store = Store(tmp_path / "data" / "state.db")
    store.init_schema()
    run, key = seed(store, name="GET /widgets")
    cid = store.record_change(run, key, "status", detail("breaking", "removed"), source_id="api")
    assert cid is not None
    res = client.post("/api/ai/draft-brief", json={"change_ids": [cid]})
    assert res.status_code == 200
    assert "Summary for the team" in res.json()["markdown"]


def test_ai_disabled_returns_403(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APIRIPPLE_ANTHROPIC_API_KEY", "sk-test")
    _write_settings(client, feature_ai=False, ai_provider="anthropic_api")
    clear_settings_cache()
    res = client.post("/api/ai/draft-brief", json={"change_ids": [1]})
    assert res.status_code == 403


def test_mcp_prompts_list(client: TestClient) -> None:
    from apiripple.agent.mcp import handle_message
    from apiripple.config import get_settings

    store = Store(get_settings().db_path())
    store.init_schema()

    reply = handle_message(
        {"jsonrpc": "2.0", "id": 1, "method": "prompts/list", "params": {}},
        lambda: store,
    )
    assert reply is not None
    names = {p["name"] for p in reply["result"]["prompts"]}
    assert "brief_draft" in names


def test_prompt_templates_versions(client: TestClient) -> None:
    res = client.get("/api/ai/prompts")
    assert res.status_code == 200
    tasks = res.json()["tasks"]
    assert tasks["brief.draft"]["version"] == "1"
