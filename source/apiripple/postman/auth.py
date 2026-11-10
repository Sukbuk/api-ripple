"""Authentication: what each endpoint documents, and the collection and request auth it needs."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

APP, USER, EITHER, NONE, UNKNOWN = "app", "user", "either", "none", "unknown"

_PATTERNS = (
    (NONE, re.compile(r"no security|none required|unauthenticated")),
    (EITHER, re.compile(r"optional")),
    (USER, re.compile(r"user context|3-?legged|three-?legged")),
    (APP, re.compile(r"app(lication)?[ -]only|2-?legged|two-?legged|client credentials")),
)


def normalize_context(raw: str) -> str:
    """One of app, user, either, none or unknown, from the page's own words."""
    text = (raw or "").strip().lower()
    if not text:
        return UNKNOWN
    for kind, pattern in _PATTERNS:
        if pattern.search(text):
            return kind
    return UNKNOWN


# Pre-request script for 2-legged tokens. pm.* only; it keeps a token until a minute before expiry.
# A request that carries its own auth (oauth2 or noauth) is left alone. The placeholders in
# angle brackets are variable names, filled in by ``two_legged_script`` so a rename carries through.
_SCRIPT = """\
if (pm.request.auth && pm.request.auth.type !== "bearer") { return; }
const token = pm.environment.get("<access_token>");
const expires = Number(pm.environment.get("<token_expires_at>") || 0);
if (token && Date.now() < expires - 60000) { return; }
pm.sendRequest({
  url: pm.environment.get("<auth_base_url>") + "/authentication/v2/token",
  method: "POST",
  header: {
    "Content-Type": "application/x-www-form-urlencoded",
    Authorization: "Basic " + btoa(
      pm.environment.get("<client_id>") + ":" + pm.environment.get("<client_secret>")
    ),
  },
  body: { mode: "urlencoded", urlencoded: [
    { key: "grant_type", value: "client_credentials" },
    { key: "scope", value: pm.environment.get("<scopes_2lo>") },
  ] },
}, (err, res) => {
  if (err || res.code !== 200) {
    console.error("APS token request failed", err || res.text());
    return;
  }
  const body = res.json();
  pm.environment.set("<access_token>", body.access_token);
  pm.environment.set("<token_expires_at>", String(Date.now() + body.expires_in * 1000));
});
"""

_SCRIPT_NAMES = (
    "access_token",
    "token_expires_at",
    "auth_base_url",
    "client_id",
    "client_secret",
    "scopes_2lo",
)


def two_legged_script(n: Callable[[str], str]) -> list[str]:
    text = _SCRIPT
    for name in _SCRIPT_NAMES:
        text = text.replace(f"<{name}>", n(name))
    return text.splitlines()


@dataclass
class AuthPlan:
    """The collection-level choice, and the scopes each token type asks for."""

    mode: str  # "none" | "3lo" | "2lo" | "bearer_only" | "mixed"
    scopes_2lo: list[str] = field(default_factory=list)
    scopes_3lo: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def uses_2lo_script(self) -> bool:
        return self.mode in ("2lo", "mixed")

    @property
    def uses_3lo(self) -> bool:
        return self.mode in ("3lo", "mixed")


def plan_auth(contexts: Iterable[tuple[str, list[str]]], override: str = "auto") -> AuthPlan:
    """``contexts`` is ``(normalized context, scopes)`` for each selected endpoint."""
    rows = list(contexts)
    warnings: list[str] = []
    unknown = sum(1 for c, _ in rows if c == UNKNOWN)
    if unknown:
        warnings.append(
            f"{unknown} endpoint(s) do not say whether they need a user or an app token; "
            "they use the 2-legged token"
        )
    needing = [(c, s) for c, s in rows if c != NONE]
    all_scopes = sorted({x for _, s in needing for x in s})
    if not needing:
        return AuthPlan(mode="none", warnings=warnings)
    if override == "bearer_only":
        return AuthPlan(mode="bearer_only", warnings=warnings)
    if override == "2lo":
        return AuthPlan(mode="2lo", scopes_2lo=all_scopes, warnings=warnings)
    if override == "3lo":
        return AuthPlan(mode="3lo", scopes_3lo=all_scopes, warnings=warnings)
    user = sorted({x for c, s in needing if c == USER for x in s})
    app = sorted({x for c, s in needing if c != USER for x in s})
    has_user = any(c == USER for c, _ in needing)
    has_app = any(c != USER for c, _ in needing)
    if has_user and has_app:
        warnings.append(
            "The selection needs both user (3-legged) and app (2-legged) tokens; requests that "
            "need a user get the OAuth 2.0 helper and the rest use the 2-legged token"
        )
        return AuthPlan(mode="mixed", scopes_2lo=app, scopes_3lo=user, warnings=warnings)
    if has_user:
        return AuthPlan(mode="3lo", scopes_3lo=user, warnings=warnings)
    return AuthPlan(mode="2lo", scopes_2lo=app, warnings=warnings)


def oauth2_block(n: Callable[[str], str]) -> dict[str, Any]:
    """Postman's OAuth 2.0 helper (authorization code), reading everything from variables."""

    def ref(name: str) -> str:
        return "{{" + n(name) + "}}"

    return {
        "type": "oauth2",
        "oauth2": [
            {"key": "grant_type", "value": "authorization_code", "type": "string"},
            {
                "key": "authUrl",
                "value": ref("auth_base_url") + "/authentication/v2/authorize",
                "type": "string",
            },
            {
                "key": "accessTokenUrl",
                "value": ref("auth_base_url") + "/authentication/v2/token",
                "type": "string",
            },
            {"key": "clientId", "value": ref("client_id"), "type": "string"},
            {"key": "clientSecret", "value": ref("client_secret"), "type": "string"},
            {"key": "scope", "value": ref("scopes_3lo"), "type": "string"},
            {"key": "redirect_uri", "value": ref("callback_url"), "type": "string"},
            {"key": "client_authentication", "value": "header", "type": "string"},
            {"key": "tokenName", "value": "aps-3lo", "type": "string"},
            {"key": "addTokenTo", "value": "header", "type": "string"},
        ],
    }


def bearer_block(n: Callable[[str], str]) -> dict[str, Any]:
    return {
        "type": "bearer",
        "bearer": [{"key": "token", "value": "{{" + n("access_token") + "}}", "type": "string"}],
    }
