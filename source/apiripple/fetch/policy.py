from __future__ import annotations

import ipaddress
import logging
import socket
from collections.abc import Callable, Iterable
from urllib.parse import urlparse

from apiripple.config import load_sources

logger = logging.getLogger(__name__)


class FetchPolicyError(ValueError):
    pass


def _host_is_blocked(host: str) -> bool:
    if not host:
        return True
    host = host.strip().lower()
    if host in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
        return True
    try:
        addr = ipaddress.ip_address(host)
        return addr.is_private or addr.is_loopback or addr.is_link_local
    except ValueError:
        pass
    try:
        for info in socket.getaddrinfo(host, None):
            ip = info[4][0]
            parsed = ipaddress.ip_address(ip)
            if parsed.is_private or parsed.is_loopback or parsed.is_link_local:
                return True
    except OSError:
        return False
    return False


def allowed_fetch_hosts(settings) -> set[str]:
    hosts: set[str] = set()
    try:
        sf = load_sources(settings)
        for url in (sf.toc_base_url, sf.page_base_url, sf.portal_base_url):
            host = urlparse(url).hostname
            if host:
                hosts.add(host.lower())
    except Exception as exc:  # noqa: BLE001
        logger.warning("Could not load sources.yaml for fetch allowlist: %s", exc)
    hosts.update(
        {
            "developer.api.autodesk.com",
            "aps.autodesk.com",
            "cdn.derivative.autodesk.com",
            "raw.githubusercontent.com",
            "api.github.com",
            "registry.npmjs.org",
        }
    )
    return hosts


def validate_fetch_url(url: str, settings, allow: set[str] | None = None) -> None:
    """SSRF guard: only known APS/GitHub/npm hosts; block private IPs (SEC-4)."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise FetchPolicyError(f"Unsupported URL scheme: {parsed.scheme}")
    host = (parsed.hostname or "").lower()
    if _host_is_blocked(host):
        raise FetchPolicyError(f"Blocked host: {host}")
    allow = allow if allow is not None else allowed_fetch_hosts(settings)
    if host not in allow and not any(host.endswith(f".{h}") for h in allow if "." in h):
        raise FetchPolicyError(f"Host not in fetch allowlist: {host}")


class FetchPolicy:
    """What a ``FetchClient`` may request. It is required, so no client is unguarded (v4 A0).

    ``from_settings`` is the normal policy: http(s) only, no private or loopback hosts, and only
    hosts from the configured sources plus the built-in allowlist. The allowlist is read once
    when the policy is built. ``unrestricted`` exists for tests that use a mock transport and is
    refused for a real network client.
    """

    def __init__(self, check: Callable[[str], None], *, unrestricted: bool = False) -> None:
        self._check = check
        self.unrestricted = unrestricted

    @classmethod
    def from_settings(cls, settings) -> FetchPolicy:
        allow = allowed_fetch_hosts(settings)
        return cls(lambda url: validate_fetch_url(url, settings, allow))

    @classmethod
    def for_hosts(cls, hosts: Iterable[str]) -> FetchPolicy:
        """Only the hosts a source has consented to (and their subdomains); never private ones."""
        allow = {h.lower() for h in hosts}
        return cls(lambda url: validate_fetch_url(url, None, allow))

    @classmethod
    def unrestricted_for_tests(cls) -> FetchPolicy:
        return cls(lambda url: None, unrestricted=True)

    def check(self, url: str) -> None:
        """Raise ``FetchPolicyError`` if the URL is not allowed."""
        self._check(url)
