from __future__ import annotations

from pathlib import Path

import pytest

from apiripple.config import Settings, clear_settings_cache
from apiripple.schedule_install import render_systemd, serve_argv


def test_serve_argv_frozen(monkeypatch) -> None:
    monkeypatch.setattr("apiripple.schedule_install.sys.frozen", True, raising=False)
    monkeypatch.setattr("apiripple.schedule_install.sys.executable", "/frozen/apiripple")
    assert serve_argv() == ["/frozen/apiripple", "serve", "--headless"]


def test_render_systemd_includes_paths(monkeypatch) -> None:
    settings = Settings(
        config_dir=Path("/cfg"),
        data_dir=Path("/data"),
        vault_dir=Path("/vault"),
        staging_dir=Path("/staging"),
    )
    monkeypatch.setattr("apiripple.schedule_install.get_settings", lambda: settings)
    clear_settings_cache()
    unit = render_systemd(["apiripple", "serve", "--headless"], system=True, user="svc")
    assert "APIRIPPLE_CONFIG_DIR=/cfg" in unit.replace("\\", "/")
    assert "User=svc" in unit
    assert "WantedBy=multi-user.target" in unit
