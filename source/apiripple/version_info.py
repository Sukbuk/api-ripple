"""PEP 440 version from package metadata (R1)."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version


def package_version() -> str:
    try:
        return version("apiripple")
    except PackageNotFoundError:
        return "1.0.0a1"


def tauri_version(pep440: str | None = None) -> str:
    """Map ``1.0.0a1`` → ``1.0.0-alpha.1`` for Tauri/Cargo/npm."""
    raw = (pep440 or package_version()).strip()
    if "a" in raw and "-alpha." not in raw:
        head, _, tail = raw.partition("a")
        if head.count(".") == 2 and tail.isdigit():
            return f"{head}-alpha.{tail}"
    if "b" in raw and "-beta." not in raw:
        head, _, tail = raw.partition("b")
        if head.count(".") == 2 and tail.isdigit():
            return f"{head}-beta.{tail}"
    return raw
