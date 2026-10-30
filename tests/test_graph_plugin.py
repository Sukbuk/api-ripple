from __future__ import annotations

import importlib
from collections.abc import Iterator
from contextlib import contextmanager

import yaml
from fastapi.testclient import TestClient

from apiripple.config import clear_settings_cache


@contextmanager
def _client(monkeypatch, tmp_path, feature_graph: str) -> Iterator[TestClient]:
    cfg = tmp_path / "config"
    cfg.mkdir()
    data = tmp_path / "data"
    data.mkdir()
    (cfg / "sources.yaml").write_text(
        yaml.safe_dump(
            {
                "toc_base_url": "https://example.com",
                "page_base_url": "https://example.com/pages",
                "portal_base_url": "https://example.com/portal",
                "sources": [],
            }
        ),
        encoding="utf-8",
    )
    (cfg / "settings.yaml").write_text("feature_graph: false\n", encoding="utf-8")
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    monkeypatch.setenv("TAS_DISABLE_API_AUTH", "1")
    monkeypatch.setenv("TAS_FEATURE_GRAPH", feature_graph)
    clear_settings_cache()
    import apiripple.web.app as app_module

    importlib.reload(app_module)
    with TestClient(app_module.app) as client:
        yield client


def test_graph_routes_hidden_when_disabled(tmp_path, monkeypatch) -> None:
    with _client(monkeypatch, tmp_path, "0") as client:
        assert client.get("/api/system/features").json()["graph"] is False
        assert client.get("/api/graph/overview").status_code == 404
        links = client.get("/api/links/graph")
        assert links.status_code == 200


def test_graph_routes_when_enabled(tmp_path, monkeypatch) -> None:
    with _client(monkeypatch, tmp_path, "1") as client:
        assert client.get("/api/system/features").json()["graph"] is True
        res = client.get("/api/graph/overview")
        assert res.status_code in (200, 503)
