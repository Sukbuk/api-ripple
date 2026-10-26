from __future__ import annotations

from tas_sync.adapters.aps_toc import ApsTocAdapter
from tas_sync.adapters.base import SourceAdapter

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
