from __future__ import annotations

import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from apiripple import defaults as packaged_defaults
from apiripple.config import is_dev_checkout
from apiripple.vault.emit import shared_template_files
from apiripple.workspace import seed_config_templates


def test_packaged_vault_templates_non_empty() -> None:
    items = packaged_defaults.iter_vault_template_md()
    assert len(items) >= 4
    paths = {rel for rel, _ in items}
    assert "_Dashboards/Overview.md" in paths


def test_seed_config_from_package_data_without_repo(tmp_path: Path) -> None:
    missing_repo = tmp_path / "no-repo"
    missing_repo.mkdir()
    seed_config_templates(tmp_path / "config", repo_root=missing_repo)
    config = tmp_path / "config"
    assert (config / "settings.yaml").is_file()
    assert (config / "sources.yaml").is_file()
    sources = (config / "sources.yaml").read_text(encoding="utf-8")
    assert "sources:" in sources


def test_shared_template_files_fallback_to_package() -> None:
    templates = shared_template_files(repo_root=Path("/nonexistent/repo"))
    assert "_Dashboards/Overview.md" in templates


def test_is_dev_checkout_in_source_tree() -> None:
    assert is_dev_checkout() is True


@pytest.mark.parametrize("name", ["settings.example.yaml", "sources.yaml"])
def test_packaged_config_files_readable(name: str) -> None:
    text = packaged_defaults.read_text(f"config/{name}")
    assert len(text) > 10


@pytest.mark.slow
def test_wheel_contains_packaged_defaults(tmp_path: Path) -> None:
    repo = Path(__file__).resolve().parents[1]
    wheelhouse = tmp_path / "wheels"
    wheelhouse.mkdir()
    wheel = subprocess.run(
        [sys.executable, "-m", "pip", "wheel", str(repo), "-w", str(wheelhouse), "--no-deps"],
        cwd=str(repo),
        capture_output=True,
        text=True,
    )
    if wheel.returncode != 0:
        pytest.skip(f"pip wheel --no-deps failed: {wheel.stderr[-500:]}")
    wheels = sorted(wheelhouse.glob("apiripple-*.whl"))
    assert wheels
    with zipfile.ZipFile(wheels[0]) as archive:
        names = set(archive.namelist())
    assert any("defaults/config/settings.example.yaml" in name for name in names)
    assert any("defaults/vault-templates" in name for name in names)


@pytest.mark.slow
def test_installed_wheel_seeds_workspace_outside_repo(tmp_path: Path) -> None:
    """Wheel install in a temp venv (not the source tree) still seeds config and vault templates."""
    repo = Path(__file__).resolve().parents[1]
    wheelhouse = tmp_path / "wheels"
    wheelhouse.mkdir()
    wheel = subprocess.run(
        [sys.executable, "-m", "pip", "wheel", str(repo), "-w", str(wheelhouse), "--no-deps"],
        cwd=str(repo),
        capture_output=True,
        text=True,
    )
    if wheel.returncode != 0:
        pytest.skip(f"pip wheel --no-deps failed: {wheel.stderr[-500:]}")

    wheels = sorted(wheelhouse.glob("apiripple-*.whl"))
    assert wheels, "wheel build produced no apiripple artifact"

    venv = tmp_path / "venv"
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
    py = venv / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    install = subprocess.run(
        [str(py), "-m", "pip", "install", str(wheels[0])],
        capture_output=True,
        text=True,
    )
    if install.returncode != 0:
        pytest.skip(f"pip install wheel needs PyPI access: {install.stderr[-500:]}")

    workspace = tmp_path / "ws"
    # Keep the OS environment (without SYSTEMROOT, Windows sockets fail with WinError 10106), but
    # drop the test fixture's workspace variables so only the three below apply.
    prefixes = ("APIRIPPLE_", "TAS_")
    base = {k: v for k, v in os.environ.items() if not k.startswith(prefixes)}
    env = {
        **base,
        "APIRIPPLE_CONFIG_DIR": str(workspace / "config"),
        "APIRIPPLE_DATA_DIR": str(workspace / "data"),
        "APIRIPPLE_VAULT_DIR": str(workspace / "vault"),
    }
    subprocess.run(
        [str(py), "-m", "apiripple.cli", "init", "--workspace", str(workspace), "--json"],
        check=True,
        env=env,
        cwd=str(tmp_path),
    )
    assert (workspace / "config" / "settings.yaml").is_file()
    assert (workspace / "config" / "sources.yaml").is_file()
    assert list((workspace / "vault").rglob("*.md")), "init did not seed vault templates"
