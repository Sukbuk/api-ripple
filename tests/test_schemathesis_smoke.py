from __future__ import annotations

from pathlib import Path

import pytest
import yaml

pytest.importorskip("schemathesis")
import schemathesis  # noqa: E402

from apiripple.web.app import app  # noqa: E402

schema = schemathesis.openapi.from_dict(app.openapi())


@pytest.fixture
def api_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from fastapi.testclient import TestClient

    from apiripple.config import clear_settings_cache, get_settings
    from apiripple.path_safety import PATH_MARKER
    from apiripple.store.db import Store

    data = tmp_path / "data"
    vault = data / "vault"
    cfg = tmp_path / "config"
    for p in (data, vault, cfg):
        p.mkdir(parents=True)
    (vault / PATH_MARKER).write_text("test", encoding="utf-8")
    (cfg / "settings.yaml").write_text(f"vault_dir: {vault.as_posix()}\n", encoding="utf-8")
    (cfg / "sources.yaml").write_text(
        yaml.safe_dump(
            {
                "toc_base_url": "https://example.com",
                "page_base_url": "https://example.com",
                "portal_base_url": "https://example.com",
                "sources": [],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    monkeypatch.setenv("TAS_VAULT_DIR", str(vault))
    monkeypatch.setenv("TAS_DISABLE_API_AUTH", "1")
    monkeypatch.setenv("TAS_TEST_ALLOW_HOSTS", "testserver")
    clear_settings_cache()
    Store(get_settings().db_path()).init_schema()
    with TestClient(app) as client:
        yield client


@pytest.mark.parametrize(
    "path,method",
    [
        ("/api/v1/system/health", "GET"),
        ("/api/v1/config", "GET"),
    ],
)
def test_v1_contract_smoke(api_client, path: str, method: str) -> None:
    operation = schema[path][method]
    response = api_client.request(method, path)
    assert response.status_code < 500
    operation.validate_response(response)
