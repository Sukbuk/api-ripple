from __future__ import annotations

from apiripple.adapters.aps_toc import ApsTocAdapter
from apiripple.adapters.base import SourceAdapter

_REGISTRY: dict[str, SourceAdapter] = {
    ApsTocAdapter.kind: ApsTocAdapter(),
}


def get_adapter(kind: str = "aps_toc") -> SourceAdapter:
    adapter = _REGISTRY.get(kind)
    if adapter is None:
        raise KeyError(f"Unknown source adapter: {kind}")
    return adapter


def default_adapter() -> SourceAdapter:
    return get_adapter("aps_toc")


def list_adapter_kinds() -> list[str]:
    return sorted(_REGISTRY)


# Roles a target can have per adapter, read from the adapters themselves.
TARGET_ROLES: dict[str, tuple[str, ...]] = {k: a.target_roles for k, a in _REGISTRY.items()}
