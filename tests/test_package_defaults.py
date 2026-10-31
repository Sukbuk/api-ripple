from __future__ import annotations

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
