from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("schemathesis")
import schemathesis  # noqa: E402
from schemathesis.checks import not_a_server_error  # noqa: E402

from tas_sync.web.app import app  # noqa: E402

schema = schemathesis.openapi.from_dict(app.openapi())


@pytest.fixture
def api_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from fastapi.testclient import TestClient

    from tas_sync.config import clear_settings_cache, get_settings
    from tas_sync.path_safety import PATH_MARKER
    from tas_sync.store.db import Store

    data = tmp_path / "data"
    vault = data / "vault"
    cfg = tmp_path / "config"
    for p in (data, vault, cfg):
        p.mkdir(parents=True)
    (vault / PATH_MARKER).write_text("test", encoding="utf-8")
    (cfg / "settings.yaml").write_text(f"vault_dir: {vault.as_posix()}\n", encoding="utf-8")
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    monkeypatch.setenv("TAS_VAULT_DIR", str(vault))
    monkeypatch.setenv("TAS_DISABLE_API_AUTH", "1")
    monkeypatch.setenv("TAS_TEST_ALLOW_HOSTS", "testserver")
    clear_settings_cache()
    Store(get_settings().db_path()).init_schema()
    return TestClient(app)


@schema.parametrize(endpoint="/api/v1/system/health")
def test_v1_health_contract(case, api_client):
    case.call_and_validate(api_client, checks=(not_a_server_error,))


@schema.parametrize(endpoint="/api/v1/config")
def test_v1_config_get_contract(case, api_client):
    case.call_and_validate(api_client, checks=(not_a_server_error,))
