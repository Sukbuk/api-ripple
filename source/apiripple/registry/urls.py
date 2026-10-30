"""URL and host rules for user-entered targets (docs/plan/v4/32 section 8)."""

from __future__ import annotations

import ipaddress
from urllib.parse import urlsplit, urlunsplit


class UnsafeUrlError(ValueError):
    """The URL can never be fetched (bad scheme, credentials, or a private address)."""

    code = "UNSAFE_URL"


class HostNotAllowedError(ValueError):
    code = "HOST_NOT_ALLOWED"


_LOCAL_NAMES = {"localhost", "localhost.localdomain", "ip6-localhost", "ip6-loopback"}


def normalize_host(host: str) -> str:
    return host.strip().strip("[]").lower().rstrip(".")


def is_private_host(host: str) -> bool:
    """True for loopback, private, link-local and unspecified addresses, and local names.

    Syntactic only: no DNS lookup, so it is safe to call from validation and import code.
    """
    host = normalize_host(host)
    if not host:
        return True
    if host in _LOCAL_NAMES or host.endswith(".localhost") or host.endswith(".local"):
        return True
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return False
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_unspecified
        or addr.is_reserved
        or addr.is_multicast
    )


def validate_allowed_host(host: str) -> str:
    """Return the normalized host, or raise ``UnsafeUrlError`` for a host that is never allowed."""
    norm = normalize_host(host)
    if not norm or "/" in norm or " " in norm or "@" in norm:
        raise UnsafeUrlError(f"Not a host name: {host!r}")
    if is_private_host(norm):
        raise UnsafeUrlError(f"Private or local hosts are always denied: {norm}")
    return norm


def canonicalize_url(url: str) -> str:
    """Stable form for de-duplication: lowercase scheme and host, no fragment or default port."""
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https"):
        raise UnsafeUrlError(
            f"Only http and https URLs are supported, got {parts.scheme or 'none'!r}"
        )
    if parts.username or parts.password:
        raise UnsafeUrlError("URLs with embedded credentials are not allowed")
    host = validate_allowed_host(parts.hostname or "")
    port = parts.port
    netloc = f"[{host}]" if ":" in host else host
    if port and not (
        (parts.scheme == "http" and port == 80) or (parts.scheme == "https" and port == 443)
    ):
        netloc = f"{netloc}:{port}"
    path = parts.path or "/"
    if len(path) > 1:
        path = path.rstrip("/") or "/"
    return urlunsplit((parts.scheme, netloc, path, parts.query, ""))


def host_of(url: str) -> str:
    return normalize_host(urlsplit(url).hostname or "")


def host_allowed(host: str, allowed: list[str]) -> bool:
    """A target host must be a consented host or a subdomain of one."""
    host = normalize_host(host)
    return any(host == a or host.endswith(f".{a}") for a in allowed)
