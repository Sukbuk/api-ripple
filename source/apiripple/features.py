from __future__ import annotations

import os

from apiripple.config import Settings, get_settings


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    return default


def graph_enabled(settings: Settings | None = None) -> bool:
    s = settings or get_settings()
    env = os.environ.get("TAS_FEATURE_GRAPH", "").strip()
    if env:
        return _env_bool("TAS_FEATURE_GRAPH", True)
    return bool(getattr(s, "feature_graph", True))


def neo4j_enabled(settings: Settings | None = None) -> bool:
    s = settings or get_settings()
    if not graph_enabled(s):
        return False
    env = os.environ.get("TAS_FEATURE_NEO4J", "").strip()
    if env:
        return _env_bool("TAS_FEATURE_NEO4J", False)
    return bool(getattr(s, "feature_neo4j", False))


GRAPH_JOB_KINDS = frozenset({"graph_rebuild", "neo4j_sync", "export"})
CORE_JOB_KINDS = frozenset({"sync", "reparse"})


def allowed_job_kinds(settings: Settings | None = None) -> frozenset[str]:
    kinds = set(CORE_JOB_KINDS)
    if graph_enabled(settings):
        kinds |= GRAPH_JOB_KINDS
    return frozenset(kinds)
