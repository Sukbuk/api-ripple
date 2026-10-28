from __future__ import annotations

from apiripple.sinks.base import Sink
from apiripple.sinks.obsidian_vault import ObsidianVaultSink

_REGISTRY: dict[str, Sink] = {
    ObsidianVaultSink.kind: ObsidianVaultSink(),
}


def get_sink(kind: str = "obsidian_vault") -> Sink:
    sink = _REGISTRY.get(kind)
    if sink is None:
        raise KeyError(f"Unknown sink: {kind}")
    return sink


def default_sink() -> Sink:
    return get_sink("obsidian_vault")
