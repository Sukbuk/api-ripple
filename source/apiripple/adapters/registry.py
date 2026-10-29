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


# Roles a target can have per adapter; the full contract (A3) replaces this with adapter metadata.
TARGET_ROLES: dict[str, tuple[str, ...]] = {"aps_toc": ("toc",)}


def list_adapter_kinds() -> list[str]:
    return sorted(_REGISTRY)
