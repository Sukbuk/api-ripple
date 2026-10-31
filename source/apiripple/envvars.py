"""Environment lookup with a legacy-prefix fallback (plan v4 BR-4).

``APIRIPPLE_X`` wins; the legacy prefix is still read and warns once per process.
"""

from __future__ import annotations

import os
import warnings

from apiripple.brand import ENV_PREFIX, LEGACY_ENV_PREFIX

_warned: set[str] = set()


def _warn_legacy(name: str) -> None:
    if name in _warned:
        return
    _warned.add(name)
    warnings.warn(
        f"Environment variable {LEGACY_ENV_PREFIX}{name} is deprecated; "
        f"use {ENV_PREFIX}{name}. The alias is removed in 2.0.",
        DeprecationWarning,
        stacklevel=3,
    )


def key(name: str) -> str | None:
    """The environment key that is set for ``name`` (new prefix first), or None."""
    if ENV_PREFIX + name in os.environ:
        return ENV_PREFIX + name
    if LEGACY_ENV_PREFIX + name in os.environ:
        _warn_legacy(name)
        return LEGACY_ENV_PREFIX + name
    return None


def is_set(name: str) -> bool:
    return key(name) is not None


def get(name: str, default: str = "") -> str:
    k = key(name)
    return os.environ[k] if k is not None else default


def set_default(name: str, value: str) -> None:
    """``os.environ.setdefault`` that respects either prefix."""
    if key(name) is None:
        os.environ[ENV_PREFIX + name] = value
