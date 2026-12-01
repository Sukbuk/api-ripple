"""The /api/cms routes: feature gating and the server-side preview-to-push binding.

These exercise only the routes' decision logic. The 409 paths return before any job is
enqueued, so no
Node subprocess is ever spawned; the audit table is seeded directly to set up the push cases.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from apiripple.cms.repo import CmsPipelineRepo, now_iso
from apiripple.config import clear_settings_cache, get_settings
from apiripple.path_safety import PATH_MARKER
from apiripple.store.db import Store
from apiripple.web.app import app


def _make_repos(tmp_path: Path) -> tuple[Path, Path]:
    hyd = tmp_path / "hyd"
    (hyd / "src").mkdir(parents=True)
    (hyd / "src" / "cli.mjs").write_text("// cli", encoding="utf-8")
    cms = tmp_path / "cms"
    (cms / "content" / "apis").mkdir(parents=True)
    (cms / "data" / "generated").mkdir(parents=True)
    return hyd, cms


@contextmanager
def _client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, feature: bool, configured: bool
) -> Iterator[TestClient]:
    data = tmp_path / "data"
    vault = data / "vault"
    cfg = tmp_path / "config"
    for p in (data, vault, cfg):
        p.mkdir(parents=True)
    (vault / PATH_MARKER).write_text("test", encoding="utf-8")

    settings_yaml: dict[str, object] = {"vault_dir": vault.as_posix()}
    if configured:
        hyd, cms = _make_repos(tmp_path)
        settings_yaml["hydration_repo_path"] = str(hyd)
        settings_yaml["cms_repo_path"] = str(cms)
    (cfg / "settings.yaml").write_text(yaml.safe_dump(settings_yaml), encoding="utf-8")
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
    if feature:
        monkeypatch.setenv("APIRIPPLE_FEATURE_CMS_PUSH", "1")
    else:
        monkeypatch.delenv("APIRIPPLE_FEATURE_CMS_PUSH", raising=False)
    clear_settings_cache()
    Store(get_settings().db_path()).init_schema()
    with TestClient(app) as client:
        yield client


def _seed_preview(**over) -> None:
    repo = CmsPipelineRepo(Store(get_settings().db_path()))
    kw = dict(
        kind="preview",
        status="completed",
        started_at=now_iso(),
        finished_at=now_iso(),
        bundle_run_id=1,
        manifest_sha256="m",
        files_added=0,
        files_changed=1,
        breaking_count=0,
        unmapped_count=0,
        summary={"cms": {"fingerprint": "fp"}},
    )
    kw.update(over)
    repo.record(**kw)


def test_feature_off_hides_the_routes(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch, feature=False, configured=False) as client:
        assert client.get("/api/cms/status").status_code == 403


def test_preview_refuses_when_not_configured(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch, feature=True, configured=False) as client:
        resp = client.post("/api/cms/preview")
        assert resp.status_code == 409
        assert resp.json()["detail"]["code"] == "CMS_NOT_CONFIGURED"


def test_push_without_a_preview_is_stale(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch, feature=True, configured=True) as client:
        resp = client.post("/api/cms/push", json={"acknowledge": False})
        assert resp.status_code == 409
        assert resp.json()["detail"]["code"] == "CMS_PREVIEW_STALE"


def test_push_requires_acknowledgement_when_breaking(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch, feature=True, configured=True) as client:
        _seed_preview(breaking_count=3)
        resp = client.post("/api/cms/push", json={"acknowledge": False})
        assert resp.status_code == 409
        assert resp.json()["detail"]["code"] == "CMS_ACK_REQUIRED"
        assert resp.json()["detail"]["breaking"] == 3


def test_status_and_history_reflect_recorded_rows(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch, feature=True, configured=True) as client:
        _seed_preview(breaking_count=1, unmapped_count=2)
        status = client.get("/api/cms/status").json()
        assert status["configured"] is True
        assert status["lastPreview"]["breaking_count"] == 1
        history = client.get("/api/cms/history").json()["history"]
        assert len(history) == 1
        inbox = client.get("/api/cms/inbox").json()
        assert inbox["generatedDirty"] is None  # summary had no generatedDirty
