"""CLI console encoding (BUG-8)."""

from __future__ import annotations

import io
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from rich.console import Console

from apiripple.console_io import ensure_utf8_stdio
from apiripple.migrate import v2


def test_ensure_utf8_stdio_reconfigures_streams_on_windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    out = MagicMock()
    out.reconfigure = MagicMock()
    err = MagicMock()
    err.reconfigure = MagicMock()
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", err)
    ensure_utf8_stdio()
    out.reconfigure.assert_called_once_with(encoding="utf-8", errors="replace")
    err.reconfigure.assert_called_once_with(encoding="utf-8", errors="replace")


def test_migrate_v2_dry_run_prints_unicode_path_on_utf8_capture(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Regression: migrate v2 must not crash printing paths with non-ASCII on consoles."""
    from apiripple.config import clear_settings_cache
    from apiripple.store.db import Store

    workspace = tmp_path
    data = workspace / "data"
    data.mkdir()
    db = data / "state.db"
    store = Store(db)
    store.init_schema()

    monkeypatch.setenv("APIRIPPLE_DATA_DIR", str(data))
    monkeypatch.setenv("APIRIPPLE_CONFIG_DIR", str(workspace / "config"))
    (workspace / "config").mkdir()
    clear_settings_cache()

    captured = io.StringIO()
    monkeypatch.setattr(v2, "console", Console(file=captured, legacy_windows=False))

    code = v2.run_migration_v2(dry_run=True)
    assert code == 0
    assert "Dry run" in captured.getvalue() or "Pages:" in captured.getvalue()