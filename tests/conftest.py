from __future__ import annotations

import os

import pytest


@pytest.fixture(autouse=True)
def _p0_test_safety_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TAS_DISABLE_API_AUTH", "1")
    monkeypatch.setenv("TAS_DISABLE_PATH_CHECKS", "1")
