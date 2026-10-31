"""A4.2: validate-and-preview, host consent and the rule for enabling a source."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import yaml
from fastapi.testclient import TestClient

import apiripple.web.scheduler as sched
from apiripple.config import Settings, clear_settings_cache
from apiripple.path_safety import PATH_MARKER
from apiripple.registry.preview import preview_source
from apiripple.registry.repo import RegistryError
from apiripple.registry.urls import UnsafeUrlError
from apiripple.web.app import app

TESTS = Path(__file__).resolve().parent
TOC = json.loads((TESTS / "fixtures" / "toc" / "golden_corpus.json").read_text(encoding="utf-8"))
CONFIG = {
    "toc_base_url": "https://cdn.example.com/toc",
    "page_base_url": "https://cdn.example.com/pages",
    "portal_base_url": "https://aps.example.com/en/docs",
}
TARGETS = [{"role": "toc", "url": "https://cdn.example.com/toc/x_v1.json"}]
HOSTS = ["cdn.example.com", "aps.example.com"]


def transport(
    toc: dict[str, Any] | None = TOC, seen: list[str] | None = None
) -> httpx.MockTransport:
    async def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(str(request.url))
        if toc is None:
            return httpx.Response(503)
        return httpx.Response(200, content=json.dumps(toc).encode("utf-8"))

    return httpx.MockTransport(handler)


def settings(tmp_path: Path) -> Settings:
    return Settings(config_dir=tmp_path, data_dir=tmp_path, vault_dir=tmp_path)


@pytest.mark.asyncio
async def test_preview_counts_documents_and_samples_titles(tmp_path: Path) -> None:
    result = await preview_source(
        settings(tmp_path),
        adapter="aps_toc",
        adapter_config=CONFIG,
        targets=TARGETS,
        allowed_hosts=HOSTS,
        transport=transport(),
    )
    assert result.ok and result.candidates == 3 and result.hosts_required == []
    assert "Getting Started" in result.samples and result.targets_checked == 1


@pytest.mark.asyncio
async def test_a_host_the_user_has_not_consented_to_is_never_fetched(tmp_path: Path) -> None:
    seen: list[str] = []
    result = await preview_source(
        settings(tmp_path),
        adapter="aps_toc",
        adapter_config=CONFIG,
        targets=TARGETS,
        allowed_hosts=["aps.example.com"],  # cdn.example.com is missing
        transport=transport(seen=seen),
    )
    assert not result.ok and result.hosts_required == ["cdn.example.com"]
    assert seen == []  # no request was made
    assert any("Allow these hosts" in i for i in result.issues)


@pytest.mark.asyncio
async def test_unreadable_or_empty_targets_do_not_pass(tmp_path: Path) -> None:
    down = await preview_source(
        settings(tmp_path),
        adapter="aps_toc",
        adapter_config=CONFIG,
        targets=TARGETS,
        allowed_hosts=HOSTS,
        transport=transport(None),
    )
    assert not down.ok and any("could not be read" in i for i in down.issues)
    empty = await preview_source(
        settings(tmp_path),
        adapter="aps_toc",
        adapter_config=CONFIG,
        targets=TARGETS,
        allowed_hosts=HOSTS,
        transport=transport({"children": []}),
    )
    assert not empty.ok and any("no documents" in i for i in empty.issues)


@pytest.mark.asyncio
async def test_preview_refuses_private_hosts_bad_roles_and_unknown_adapters(tmp_path: Path) -> None:
    common: dict[str, Any] = {"adapter_config": CONFIG, "allowed_hosts": HOSTS}
    with pytest.raises(UnsafeUrlError):
        await preview_source(
            settings(tmp_path),
            adapter="aps_toc",
            targets=[{"role": "toc", "url": "http://127.0.0.1/x.json"}],
            **common,
        )
    with pytest.raises(RegistryError):
        await preview_source(
            settings(tmp_path),
            adapter="aps_toc",
            targets=[{"role": "spec", "url": TARGETS[0]["url"]}],
            **common,
        )
    with pytest.raises(RegistryError):
        await preview_source(settings(tmp_path), adapter="nope", targets=TARGETS, **common)
    with pytest.raises(UnsafeUrlError):
        await preview_source(
            settings(tmp_path),
            adapter="aps_toc",
            adapter_config=CONFIG,
            targets=TARGETS,
            allowed_hosts=["10.0.0.0/8"],
        )


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    data, cfg = tmp_path / "data", tmp_path / "config"
    vault = data / "vault"
    for p in (data, vault, cfg):
        p.mkdir(parents=True)
    (vault / PATH_MARKER).write_text("test", encoding="utf-8")
    (cfg / "settings.yaml").write_text(f"vault_dir: {vault.as_posix()}\n", encoding="utf-8")
    (cfg / "sources.yaml").write_text(
        yaml.safe_dump(
            {
                "toc_base_url": "https://toc.example.com",
                "page_base_url": "https://pages.example.com",
                "portal_base_url": "https://portal.example.com/en/docs",
                "sources": [],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    monkeypatch.setenv("TAS_VAULT_DIR", str(vault))
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    clear_settings_cache()
    sched.shutdown_scheduler()
    with TestClient(app) as c:
        yield c
    sched.shutdown_scheduler()
    clear_settings_cache()


def create(client: TestClient, *, hosts: list[str], with_target: bool) -> None:
    r = client.post(
        "/api/registry/domains/aps/sources",
        json={
            "id": "w_v1",
            "display_name": "Wizard",
            "adapter": "aps_toc",
            "vault_subfolder": "Wizard",
            "adapter_config": CONFIG,
            "allowed_hosts": hosts,
        },
    )
    assert r.status_code == 201
    if with_target:
        assert client.post("/api/registry/sources/w_v1/targets", json=TARGETS[0]).status_code == 201


def enable(client: TestClient) -> Any:
    rev = client.get("/api/registry/sources/w_v1").json()["revision"]
    return client.patch("/api/registry/sources/w_v1", json={"revision": rev, "enabled": True})


def test_a_source_without_a_target_cannot_be_enabled(client: TestClient) -> None:
    create(client, hosts=HOSTS, with_target=False)
    r = enable(client)
    assert r.status_code == 422 and "at least one enabled target" in r.json()["detail"]
    assert client.get("/api/registry/sources/w_v1").json()["enabled"] is False


def test_a_source_whose_hosts_are_not_consented_cannot_be_enabled(client: TestClient) -> None:
    create(client, hosts=["aps.example.com"], with_target=False)
    r = enable(client)
    assert r.status_code == 422 and "allowed_hosts" in r.json()["detail"]


def test_a_complete_source_is_enabled_and_scheduled_work_can_follow(client: TestClient) -> None:
    create(client, hosts=HOSTS, with_target=True)
    assert enable(client).status_code == 200
    assert client.get("/api/registry/sources/w_v1").json()["enabled"] is True


def test_preview_endpoint_reports_missing_consent_without_fetching(client: TestClient) -> None:
    body = {
        "adapter": "aps_toc",
        "adapter_config": CONFIG,
        "targets": TARGETS,
        "allowed_hosts": [],
    }
    r = client.post("/api/registry/sources/preview", json=body)
    assert r.status_code == 200
    out = r.json()
    assert out["ok"] is False and out["hosts_required"] == ["aps.example.com", "cdn.example.com"]
    bad = client.post(
        "/api/registry/sources/preview",
        json={**body, "targets": [{"role": "toc", "url": "http://localhost/x.json"}]},
    )
    assert bad.status_code == 422 and bad.json()["code"] == "UNSAFE_URL"
