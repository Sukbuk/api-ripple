from __future__ import annotations

import os

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--update-golden",
        action="store_true",
        default=False,
        help="Rewrite tests/golden/vault from current pipeline output",
    )


@pytest.fixture(autouse=True)
def _p0_test_safety_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TAS_DISABLE_API_AUTH", "1")
    monkeypatch.setenv("TAS_TEST_ALLOW_HOSTS", "testserver")


@pytest.fixture(autouse=True)
def _reset_web_runtime_after_test() -> None:
    """Tear down scheduler/worker when tests use TestClient without a context manager."""
    yield
    from apiripple.web import jobs as jobs_mod
    from apiripple.web.scheduler import shutdown_scheduler

    shutdown_scheduler()
    jobs_mod._worker_task = None
    jobs_mod._main_loop = None
