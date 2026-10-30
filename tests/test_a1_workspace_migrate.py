"""BR-9: legacy workspace migration (dry run, copy, verify, original kept)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from apiripple import workspace_migrate as wm


def _make_legacy(root: Path) -> None:
    (root / "vault" / "APS").mkdir(parents=True)
    (root / "vault" / "APS" / "note.md").write_text("hello", encoding="utf-8")
    (root / "config").mkdir()
    (root / "config" / "settings.yaml").write_text("max_retries: 3\n", encoding="utf-8")
    (root / "data").mkdir()
    con = sqlite3.connect(root / "data" / "state.db")
    con.execute("CREATE TABLE t(x)")
    con.commit()
    con.close()


def test_dry_run_changes_nothing(tmp_path: Path) -> None:
    src, dst = tmp_path / "old", tmp_path / "new"
    _make_legacy(src)
    report = wm.migrate(apply=False, source=src, target=dst)
    assert not report.applied and report.before.files == 3
    assert src.is_dir() and not dst.exists()


def test_apply_copies_verifies_and_keeps_original(tmp_path: Path) -> None:
    src, dst = tmp_path / "old", tmp_path / "new"
    _make_legacy(src)
    report = wm.migrate(apply=True, source=src, target=dst)
    assert report.applied and report.ok
    assert (dst / "vault" / "APS" / "note.md").read_text(encoding="utf-8") == "hello"
    assert report.after.files == report.before.files
    assert not src.exists() and Path(report.original_kept_at).is_dir()


def test_refuses_non_empty_target(tmp_path: Path) -> None:
    src, dst = tmp_path / "old", tmp_path / "new"
    _make_legacy(src)
    dst.mkdir()
    (dst / "x").write_text("1")
    with pytest.raises(FileExistsError):
        wm.migrate(apply=True, source=src, target=dst)
    assert src.is_dir()


def test_warns_about_absolute_paths_in_settings(tmp_path: Path) -> None:
    src, dst = tmp_path / "old", tmp_path / "new"
    _make_legacy(src)
    (src / "config" / "settings.yaml").write_text(f"vault_dir: {src}/vault\n", encoding="utf-8")
    assert wm.migrate(apply=False, source=src, target=dst).warnings


def test_default_workspace_stays_legacy_until_migrated(tmp_path: Path, monkeypatch) -> None:
    old, new = tmp_path / "tas", tmp_path / "apiripple"
    old.mkdir()
    monkeypatch.setattr(wm, "legacy_root", lambda: old)
    monkeypatch.setattr(wm, "new_root", lambda: new)
    from apiripple.workspace import user_workspace_root

    assert wm.pending() and user_workspace_root() == old
    new.mkdir()
    assert not wm.pending() and user_workspace_root() == new


def test_health_reports_migration_pending_only_for_the_default_workspace(
    tmp_path: Path, monkeypatch
) -> None:
    from tests.test_openapi_v1 import _client

    old = tmp_path / "legacy"
    old.mkdir()
    monkeypatch.setattr(wm, "legacy_root", lambda: old)
    monkeypatch.setattr(wm, "new_root", lambda: tmp_path / "apiripple-new")
    with _client(tmp_path / "ws", monkeypatch) as client:
        # explicit data/vault paths are in use, so there is nothing to migrate for this workspace
        assert client.get("/api/system/health").json()["workspace_migration_pending"] is False
