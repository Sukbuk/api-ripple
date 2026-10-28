from __future__ import annotations

import json
from pathlib import Path

import pytest

from apiripple.config import Settings, clear_settings_cache
from apiripple.sources.resolver import TargetResolver
from apiripple.sources.scope import SourceScope, filter_discovered_pages
from apiripple.discovery.toc import discover_from_toc_json

FIXTURE_TOC = Path(__file__).parent / "fixtures" / "toc" / "mini_acc_v1.json"


@pytest.fixture
def mini_toc() -> dict:
    return json.loads(FIXTURE_TOC.read_text(encoding="utf-8"))


@pytest.fixture
def resolver(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TargetResolver:
    cfg = tmp_path / "config"
    cfg.mkdir()
    import yaml

    (cfg / "sources.yaml").write_text(
        yaml.safe_dump(
            {
                "toc_base_url": "https://cdn.example.com",
                "page_base_url": "https://cdn.example.com",
                "portal_base_url": "https://aps.autodesk.com/en/docs",
                "sources": [
                    {
                        "id": "mini_acc_v1",
                        "title": "Autodesk Construction Cloud APIs",
                        "enabled": True,
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    clear_settings_cache()
    settings = Settings(config_dir=cfg)
    return TargetResolver(settings)


def test_resolve_toc_id_as_whole_source(resolver: TargetResolver, mini_toc: dict) -> None:
    r = resolver.resolve("mini_acc_v1", toc_json=mini_toc)
    assert r is not None
    assert r.scope_kind == "source"
    assert r.page_count == 1
    assert r.scope.mode == "whole"


def test_resolve_portal_page_url(resolver: TargetResolver, mini_toc: dict) -> None:
    url = (
        "https://aps.autodesk.com/en/docs/acc/v1/reference/http/assets/"
        "assets-assets-batch-create-POST-v2"
    )
    r = resolver.resolve(url, toc_json=mini_toc)
    assert r is not None
    assert r.scope_kind == "page"
    assert r.page_count == 1
    assert r.scope.mode == "pages"


def test_resolve_portal_subtree(resolver: TargetResolver, mini_toc: dict) -> None:
    url = "https://aps.autodesk.com/en/docs/acc/v1/reference/http"
    r = resolver.resolve(url, toc_json=mini_toc)
    assert r is not None
    assert r.scope_kind == "subtree"
    assert r.scope.mode == "subtree"
    assert r.page_count >= 1


def test_resolve_unknown_returns_none(resolver: TargetResolver, mini_toc: dict) -> None:
    assert resolver.resolve("https://example.com/not-aps", toc_json=mini_toc) is None


def test_scoped_filter_limits_pages(mini_toc: dict) -> None:
    pages = discover_from_toc_json(
        "mini_acc_v1",
        "Autodesk Construction Cloud APIs",
        "https://aps.autodesk.com/en/docs",
        mini_toc,
    )
    scope = SourceScope(mode="subtree", include_prefixes=["acc/reference/http/assets"])
    scoped = filter_discovered_pages(pages, source_ids=None, scope=scope)
    assert len(scoped) == 1
    assert scoped[0].url_path == "assets-assets-batch-create-POST-v2"
