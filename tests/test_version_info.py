from __future__ import annotations

from apiripple.version_info import package_version, tauri_version


def test_tauri_version_maps_pep440_alpha() -> None:
    assert tauri_version("1.0.0a1") == "1.0.0-alpha.1"
    assert tauri_version("2.1.0b3") == "2.1.0-beta.3"


def test_package_version_matches_pyproject() -> None:
    assert package_version() == "1.0.0a1"
