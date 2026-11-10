"""v6 PR6: optional BYOK Claude AI endpoints."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from apiripple.ai.client import AnthropicClient
from apiripple.config import clear_settings_cache
from apiripple.path_safety import PATH_MARKER
from apiripple.store.db import Store
from apiripple.web.app import app
from tests.test_a6_intel import detail, seed


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    data, cfg = tmp_path / "data", tmp_path / "config"
    vault = data / "vault"
    for p in (data, vault, cfg):
        p.mkdir(parents=True)
    (vault / PATH_MARKER).write_text("test", encoding="utf-8")
    (cfg / "settings.yaml").write_text(
        yaml.safe_dump({"vault_dir": vault.as_posix(), "feature_ai": True}),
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
    clear_settings_cache()
    return TestClient(app)




def test_ai_status_without_key(client: TestClient) -> None:
    res = client.get("/api/ai/status")
    assert res.status_code == 200
    body = res.json()
    assert body["feature_ai"] is True
    assert body["key_set"] is False
    assert body["available"] is False


def test_draft_brief_requires_key(client: TestClient, tmp_path: Path) -> None:
    store = Store(tmp_path / "data" / "state.db")
    store.init_schema()
    run, key = seed(store, name="GET /widgets")
    cid = store.record_change(run, key, "status", detail("breaking", "removed"), source_id="api")
    assert cid is not None
    res = client.post("/api/ai/draft-brief", json={"change_ids": [cid]})
    assert res.status_code == 503


def test_draft_brief_mocked(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APIRIPPLE_ANTHROPIC_API_KEY", "sk-test")
    clear_settings_cache()
    store = Store(tmp_path / "data" / "state.db")
    store.init_schema()
    run, key = seed(store, name="GET /widgets")
    cid = store.record_change(run, key, "status", detail("breaking", "removed"), source_id="api")
    assert cid is not None

    import httpx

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
        "apiripple.ai.services.AnthropicClient",
        lambda *a, **k: AnthropicClient(api_key="sk-test", transport=transport),
    )

    res = client.post("/api/ai/draft-brief", json={"change_ids": [cid], "title": "Weekly"})
    assert res.status_code == 200
    body = res.json()
    assert body["generated_draft"] is True
    assert "Generated draft" in body["markdown"]
    assert "Summary for the team" in body["markdown"]
    assert "## Source evidence" in body["markdown"]
    assert "Observed" in captured["body"]["messages"][0]["content"]


def test_ai_disabled_returns_403(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APIRIPPLE_ANTHROPIC_API_KEY", "sk-test")
    from apiripple.config import get_settings

    path = get_settings().resolved_config_dir() / "settings.yaml"
    path.write_text(
        yaml.safe_dump(
            {"vault_dir": str(get_settings().resolved_vault_dir()), "feature_ai": False}
        ),
        encoding="utf-8",
    )
    clear_settings_cache()
    res = client.post("/api/ai/draft-brief", json={"change_ids": [1]})
    assert res.status_code == 403
