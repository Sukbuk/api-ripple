"""Single source of truth for the product name and persisted identifiers (plan v4 BR-2).

The name is interim: display strings and identifiers change here, and the legacy
aliases keep old installs, vaults and scripts working through 1.x.
"""

from __future__ import annotations

APP_NAME = "APIRipple"
APP_SLUG = "apiripple"
TAGLINE = "Know what changed. Follow the connections."
REPO_URL = "https://github.com/Sukbuk/tas-sync"  # legacy-brand: until the repo is renamed

ENV_PREFIX = "APIRIPPLE_"
LEGACY_ENV_PREFIX = "TAS_"  # legacy-brand

API_TOKEN_HEADER = "X-APIRipple-Token"
LEGACY_API_TOKEN_HEADER = "X-TAS-API-Token"  # legacy-brand

# Vault markers. Readers accept both forever; writers use the new form only when
# a note is rewritten anyway, so users never see a rename-only diff (BR-7).
REGION_MARKER = "apiripple"
LEGACY_REGION_MARKER = "tas-sync"  # legacy-brand
OWNED_MARKER = ".apiripple-owned"
LEGACY_OWNED_MARKER = ".tas-sync-owned"  # legacy-brand

ONTOLOGY_NS = "urn:apiripple:ontology#"
ENTITY_NS = "urn:apiripple:entity:"

LEGACY_CLI = "tas-sync"  # legacy-brand
CLI_NAME = APP_SLUG
SCHEDULER_JOB_ID = "apiripple-run"
LEGACY_SCHEDULER_JOB_ID = "tas-sync-run"  # legacy-brand


def user_agent(version: str | None = None) -> str:
    """HTTP user agent (BR-14)."""
    if version is None:
        try:
            from importlib.metadata import version as _v

            version = _v(APP_SLUG)
        except Exception:
            version = "0.1"
    return f"{APP_NAME}/{version} (+{REPO_URL})"
