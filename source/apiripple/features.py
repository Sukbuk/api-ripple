from __future__ import annotations

from apiripple import envvars
from apiripple.config import Settings, get_settings


def _env_bool(name: str, default: bool) -> bool:
    raw = envvars.get(name).strip().lower()
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    return default


def graph_enabled(settings: Settings | None = None) -> bool:
    s = settings or get_settings()
    env = envvars.get("FEATURE_GRAPH").strip()
    if env:
        return _env_bool("FEATURE_GRAPH", True)
    return bool(getattr(s, "feature_graph", True))


def ai_enabled(settings: Settings | None = None) -> bool:
    s = settings or get_settings()
    env = envvars.get("FEATURE_AI").strip()
    if env:
        return _env_bool("FEATURE_AI", False)
    return bool(getattr(s, "feature_ai", False))


def experimental_enabled(settings: Settings | None = None) -> bool:
    """Post-alpha surfaces: briefs, customers, deadlines (v6 P2–P3). Off by default for alpha."""
    s = settings or get_settings()
    env = envvars.get("FEATURE_EXPERIMENTAL").strip()
    if env:
        return _env_bool("FEATURE_EXPERIMENTAL", False)
    return bool(getattr(s, "feature_experimental", False))


def coaching_enabled(settings: Settings | None = None) -> bool:
    """API coaching slide decks (ROADMAP §9). Off by default until release gate."""
    s = settings or get_settings()
    env = envvars.get("FEATURE_COACHING_DECKS").strip()
    if env:
        return _env_bool("FEATURE_COACHING_DECKS", False)
    return bool(getattr(s, "feature_coaching_decks", False))


def discovery_enabled(settings: Settings | None = None) -> bool:
    """Page discovery for Web pages sources (ROADMAP §11). Off by default."""
    s = settings or get_settings()
    env = envvars.get("FEATURE_DISCOVERY").strip()
    if env:
        return _env_bool("FEATURE_DISCOVERY", False)
    return bool(getattr(s, "feature_discovery", False))


def cms_push_enabled(settings: Settings | None = None) -> bool:
    """Pipeline control center (ROADMAP §10): preview and push the bundle. Off by default."""
    s = settings or get_settings()
    env = envvars.get("FEATURE_CMS_PUSH").strip()
    if env:
        return _env_bool("FEATURE_CMS_PUSH", False)
    return bool(getattr(s, "feature_cms_push", False))


def neo4j_enabled(settings: Settings | None = None) -> bool:
    s = settings or get_settings()
    if not graph_enabled(s):
        return False
    env = envvars.get("FEATURE_NEO4J").strip()
    if env:
        return _env_bool("FEATURE_NEO4J", False)
    return bool(getattr(s, "feature_neo4j", False))


GRAPH_JOB_KINDS = frozenset({"graph_rebuild", "neo4j_sync", "export"})
CORE_JOB_KINDS = frozenset({"sync", "reparse"})
CMS_JOB_KINDS = frozenset({"cms_preview", "cms_push"})


def allowed_job_kinds(settings: Settings | None = None) -> frozenset[str]:
    kinds = set(CORE_JOB_KINDS)
    if graph_enabled(settings):
        kinds |= GRAPH_JOB_KINDS
    if cms_push_enabled(settings):
        kinds |= CMS_JOB_KINDS
    return frozenset(kinds)
