"""A2: registry API contract, error codes and startup import."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from apiripple.config import clear_settings_cache
from apiripple.path_safety import PATH_MARKER
from apiripple.web.app import app


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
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
                "toc_base_url": "https://toc.example.com",
                "page_base_url": "https://pages.example.com",
                "portal_base_url": "https://portal.example.com/en/docs",
                "sources": [
                    {"id": "a_v1", "title": "Alpha", "enabled": True},
                    {"id": "b_v1", "title": "Beta", "enabled": False},
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("TAS_DATA_DIR", str(data))
    monkeypatch.setenv("TAS_VAULT_DIR", str(vault))
    monkeypatch.setenv("TAS_CONFIG_DIR", str(cfg))
    clear_settings_cache()
    with TestClient(app) as c:
        yield c
    clear_settings_cache()


def test_startup_imports_aps_domain_once(client: TestClient) -> None:
    domains = client.get("/api/registry/domains").json()
    assert [d["id"] for d in domains] == ["aps"]
    sources = client.get("/api/registry/domains/aps/sources").json()
    assert {s["id"]: s["enabled"] for s in sources} == {"a_v1": True, "b_v1": False}
    targets = client.get("/api/registry/sources/a_v1/targets").json()
    assert targets[0]["url"] == "https://toc.example.com/a_v1.json"


def test_v1_alias_and_adapters(client: TestClient) -> None:
    roles = {a["kind"]: a["target_roles"] for a in client.get("/api/v1/registry/adapters").json()}
    assert roles == {
        "aps_toc": ["toc"],
        "feed": ["feed"],
        "openapi": ["spec"],
        "url_list": ["page"],
    }


def test_domain_lifecycle_and_error_codes(client: TestClient) -> None:
    created = client.post(
        "/api/registry/domains",
        json={"id": "partner", "display_name": "Partner APIs", "vault_folder": "Partner"},
    )
    assert created.status_code == 201
    dom = created.json()
    dup = client.post(
        "/api/registry/domains",
        json={"id": "other", "display_name": "O", "vault_folder": "Partner"},
    )
    assert dup.status_code == 409 and dup.json()["code"] == "CONFLICT"
    assert dup.headers["content-type"].startswith("application/problem+json")
    bad = client.post(
        "/api/registry/domains",
        json={"id": "Bad Id", "display_name": "x", "vault_folder": "x"},
    )
    assert bad.status_code == 422 and bad.json()["code"] == "VALIDATION_ERROR"
    unsafe_folder = client.post(
        "/api/registry/domains",
        json={"id": "z", "display_name": "x", "vault_folder": "../escape"},
    )
    assert unsafe_folder.status_code == 422
    ok = client.patch(
        f"/api/registry/domains/{dom['id']}",
        json={"revision": dom["revision"], "display_name": "Partners"},
    )
    assert ok.status_code == 200 and ok.json()["revision"] == dom["revision"] + 1
    stale = client.patch(
        f"/api/registry/domains/{dom['id']}",
        json={"revision": dom["revision"], "display_name": "Late"},
    )
    assert stale.status_code == 409 and stale.json()["code"] == "STALE_REVISION"
    assert client.get("/api/registry/domains/nope").json()["code"] == "NOT_FOUND"


def test_schedule_validation(client: TestClient) -> None:
    dom = client.get("/api/registry/domains/aps").json()

    def patch(schedule: dict) -> int:
        current = client.get("/api/registry/domains/aps").json()
        return client.patch(
            "/api/registry/domains/aps",
            json={"revision": current["revision"], "schedule": schedule},
        ).status_code

    assert patch({"mode": "interval", "minutes": 5}) == 422
    assert patch({"mode": "cron", "expr": "* * *", "tz": "UTC"}) == 422
    assert patch({"mode": "cron", "expr": "0 6 * * *", "tz": "Mars/Base"}) == 422
    assert patch({"mode": "weekly"}) == 422
    assert patch({"mode": "interval", "minutes": 60}) == 200
    assert patch({"mode": "cron", "expr": "0 6 * * *", "tz": "Australia/Sydney"}) == 200
    assert dom["schedule"] is None


def test_source_creation_requires_known_adapter_and_safe_hosts(client: TestClient) -> None:
    client.post(
        "/api/registry/domains",
        json={"id": "d", "display_name": "D", "vault_folder": "D"},
    )
    body = {
        "id": "spec_v1",
        "display_name": "Spec",
        "adapter": "not_a_connector",
        "vault_subfolder": "Spec",
    }
    assert client.post("/api/registry/domains/d/sources", json=body).status_code == 422
    body["adapter"] = "aps_toc"
    for host in ("127.0.0.1", "10.0.0.0/8", "localhost"):
        r = client.post(
            "/api/registry/domains/d/sources", json={**body, "allowed_hosts": [host]}
        )
        assert r.status_code == 422 and r.json()["code"] in ("UNSAFE_URL", "VALIDATION_ERROR")
    created = client.post(
        "/api/registry/domains/d/sources", json={**body, "allowed_hosts": ["Example.com"]}
    )
    assert created.status_code == 201
    assert created.json()["allowed_hosts"] == ["example.com"]
    assert created.json()["enabled"] is False
    again = client.post("/api/registry/domains/d/sources", json=body)
    assert again.status_code == 409


def test_targets_need_consented_host(client: TestClient) -> None:
    client.post(
        "/api/registry/domains",
        json={"id": "d", "display_name": "D", "vault_folder": "D"},
    )
    client.post(
        "/api/registry/domains/d/sources",
        json={
            "id": "s",
            "display_name": "S",
            "adapter": "aps_toc",
            "vault_subfolder": "S",
            "allowed_hosts": ["example.com"],
        },
    )
    url = "/api/registry/sources/s/targets"
    other = client.post(url, json={"role": "toc", "url": "https://evil.test/x.json"})
    assert other.status_code == 422 and other.json()["code"] == "HOST_NOT_ALLOWED"
    private = client.post(url, json={"role": "toc", "url": "http://127.0.0.1/x.json"})
    assert private.status_code == 422 and private.json()["code"] == "UNSAFE_URL"
    wrong_role = client.post(url, json={"role": "spec", "url": "https://example.com/x.json"})
    assert wrong_role.status_code == 422
    one = client.post(url, json={"role": "toc", "url": "https://docs.example.com/x.json"})
    assert one.status_code == 201
    again = client.post(url, json={"role": "toc", "url": "https://docs.example.com/x.json/"})
    assert again.json()["id"] == one.json()["id"]
    assert len(client.get(url).json()) == 1
    assert client.delete(f"{url}/{one.json()['id']}").status_code == 204
    assert client.delete(f"{url}/{one.json()['id']}").status_code == 404


def test_archive_hides_source(client: TestClient) -> None:
    assert client.post("/api/registry/sources/b_v1/archive").json()["archived_at"]
    ids = [s["id"] for s in client.get("/api/registry/sources").json()]
    assert ids == ["a_v1"]
    assert client.post("/api/registry/sources/b_v1/restore").json()["archived_at"] is None


def test_config_export_and_dry_run_import(client: TestClient) -> None:
    text = client.get("/api/registry/config/export").text
    assert text.startswith("schema_version: 1")
    other = text.replace("id: aps", "id: copy").replace("vault_folder: APS", "vault_folder: Copy")
    other = other.replace("id: a_v1", "id: c_a").replace("id: b_v1", "id: c_b")
    dry = client.post("/api/registry/config/import", json={"text": other})
    assert dry.status_code == 200 and dry.json()["domains_created"] == ["copy"]
    assert client.get("/api/registry/domains/copy").status_code == 404
    bad = client.post("/api/registry/config/import", json={"text": "schema_version: 9"})
    assert bad.status_code == 422
    applied = client.post("/api/registry/config/import?dry_run=false", json={"text": other})
    assert applied.json()["sources_created"] == ["c_a", "c_b"]
    assert client.get("/api/registry/sources/c_a").json()["enabled"] is False
