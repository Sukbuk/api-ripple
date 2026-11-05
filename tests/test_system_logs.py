"""Tests for in-memory log tail API (diagnostics drawer)."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from apiripple.config import clear_settings_cache
from apiripple.logging_config import configure_logging
from apiripple.web.app import app


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("APIRIPPLE_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("APIRIPPLE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("APIRIPPLE_VAULT_DIR", str(tmp_path / "vault"))
    monkeypatch.setenv("APIRIPPLE_DISABLE_API_AUTH", "1")
    clear_settings_cache()
    configure_logging(tmp_path / "data", level=logging.INFO)
    return TestClient(app)


def test_logs_recent_returns_buffered_lines(client: TestClient) -> None:
    log = logging.getLogger("apiripple.test_logs")
    log.info("diagnostics line alpha")
    log.warning("diagnostics line beta")

    first = client.get("/api/system/logs/recent?limit=50")
    assert first.status_code == 200
    body = first.json()
    assert body["max_seq"] >= 2
    messages = [row["message"] for row in body["lines"]]
    assert any("alpha" in m for m in messages)
    assert any("beta" in m for m in messages)

    max_seq = body["max_seq"]
    second = client.get(f"/api/system/logs/recent?after_seq={max_seq}&limit=50")
    assert second.status_code == 200
    assert all(row["seq"] > max_seq for row in second.json()["lines"])


def test_logs_recent_requires_auth_when_enabled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from apiripple.web import security

    monkeypatch.setenv("APIRIPPLE_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setenv("APIRIPPLE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("APIRIPPLE_VAULT_DIR", str(tmp_path / "vault"))
    monkeypatch.delenv("APIRIPPLE_DISABLE_API_AUTH", raising=False)
    monkeypatch.delenv("TAS_DISABLE_API_AUTH", raising=False)
    monkeypatch.setenv("APIRIPPLE_API_TOKEN", "logs-test-token")
    security.reset_api_token_for_tests()
    clear_settings_cache()
    configure_logging(tmp_path / "data", level=logging.INFO)
    try:
        with TestClient(app) as client:
            assert client.get("/api/system/logs/recent").status_code == 401
    finally:
        security.reset_api_token_for_tests()
