from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

from apiripple.config import load_sources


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
    except Exception:  # noqa: BLE001
        pass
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


def validate_fetch_url(url: str, settings) -> None:
    """SSRF guard: only known APS/GitHub/npm hosts; block private IPs (SEC-4)."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise FetchPolicyError(f"Unsupported URL scheme: {parsed.scheme}")
    host = (parsed.hostname or "").lower()
    if _host_is_blocked(host):
        raise FetchPolicyError(f"Blocked host: {host}")
    allow = allowed_fetch_hosts(settings)
    if host not in allow and not any(host.endswith(f".{h}") for h in allow if "." in h):
        raise FetchPolicyError(f"Host not in fetch allowlist: {host}")
