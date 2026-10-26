from __future__ import annotations

from tas_sync.config import Settings, enabled_sources
from tas_sync.vault.emit import _sanitize_segment


def aps_folder_names_for_source_filter(
    settings: Settings,
    source_filter: list[str],
) -> set[str]:
    """Top-level ``APS/`` folder names to replace during a scoped vault merge.

    Uses each source's configured ``title``, which must match the TOC ``api_name``
    used when emitting notes (see ``sources.yaml``).
    """
    enabled_by_id = {s.id: s for s in enabled_sources(settings)}
    return {
        _sanitize_segment(enabled_by_id[sid].title)
        for sid in source_filter
        if sid in enabled_by_id
    }
