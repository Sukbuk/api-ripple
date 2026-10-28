"""A0: the API token is never served to the browser; a session cookie is issued for the token."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

import pytest

from apiripple.web import security
from tests.test_openapi_v1 import _client as _base_client


@contextmanager
def _client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """The shared helper disables auth; switch it back on once the app is up (read per request)."""
    with _base_client(tmp_path, monkeypatch) as client:
        monkeypatch.delenv("TAS_DISABLE_API_AUTH", raising=False)
        monkeypatch.delenv("APIRIPPLE_DISABLE_API_AUTH", raising=False)
        yield client

TOKEN = "s3cret-token-for-tests"


@pytest.fixture
def authed(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("TAS_DISABLE_API_AUTH", raising=False)
    monkeypatch.delenv("APIRIPPLE_DISABLE_API_AUTH", raising=False)
    monkeypatch.setenv("APIRIPPLE_API_TOKEN", TOKEN)
    security.reset_api_token_for_tests()
    yield
    security.reset_api_token_for_tests()


def test_session_never_returns_the_token(authed, tmp_path: Path, monkeypatch) -> None:
    with _client(tmp_path, monkeypatch) as client:
        body = client.get("/api/system/session").json()
        assert body == {"auth_disabled": False, "authenticated": False}
        assert TOKEN not in client.get("/api/system/session").text


def test_api_requires_auth_when_a_token_is_set(authed, tmp_path: Path, monkeypatch) -> None:
    with _client(tmp_path, monkeypatch) as client:
        assert client.get("/api/system/health").status_code == 401
        assert client.get("/api/system/health?token=" + TOKEN).status_code == 401  # no query tokens
        for headers in (
            {"X-APIRipple-Token": TOKEN},
            {"X-TAS-API-Token": TOKEN},  # legacy-brand
            {"Authorization": f"Bearer {TOKEN}"},
        ):
            assert client.get("/api/system/health", headers=headers).status_code == 200


def test_login_sets_an_httponly_strict_cookie_that_authenticates(
    authed, tmp_path: Path, monkeypatch
) -> None:
    with _client(tmp_path, monkeypatch) as client:
        bad = client.post("/api/system/session", json={"token": "nope"})
        assert bad.status_code == 401 and "set-cookie" not in bad.headers

        ok = client.post("/api/system/session", json={"token": TOKEN})
        assert ok.status_code == 200 and ok.json()["authenticated"] is True
        cookie = ok.headers["set-cookie"].lower()
        assert "httponly" in cookie and "samesite=strict" in cookie
        assert TOKEN not in ok.headers["set-cookie"]  # the cookie is derived, not the token

        assert client.get("/api/system/session").json()["authenticated"] is True
        assert client.get("/api/system/health").status_code == 200


def test_logout_clears_the_session(authed, tmp_path: Path, monkeypatch) -> None:
    with _client(tmp_path, monkeypatch) as client:
        client.post("/api/system/session", json={"token": TOKEN})
        client.delete("/api/system/session")
        assert client.get("/api/system/health").status_code == 401


def test_forged_cookie_is_rejected(authed, tmp_path: Path, monkeypatch) -> None:
    with _client(tmp_path, monkeypatch) as client:
        client.cookies.set(security.SESSION_COOKIE, "deadbeef")
        assert client.get("/api/system/health").status_code == 401


def test_loopback_without_a_token_stays_open(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("APIRIPPLE_API_TOKEN", raising=False)
    monkeypatch.delenv("TAS_API_TOKEN", raising=False)
    monkeypatch.setenv("APIRIPPLE_DISABLE_API_AUTH", "1")
    security.reset_api_token_for_tests()
    with _base_client(tmp_path, monkeypatch) as client:
        assert client.get("/api/system/session").json() == {
            "auth_disabled": True,
            "authenticated": True,
        }
        assert client.get("/api/system/health").status_code == 200
