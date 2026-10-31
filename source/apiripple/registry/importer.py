"""Bootstrap import of ``config/sources.yaml`` into the registry as domain ``aps`` (A2).

The ``vault_subfolder`` is the folder the source's notes already live in (the TOC's ``api_title``
can differ from the configured ``title``); only a source with no notes yet falls back to the
sanitized title. Idempotent: a source that already exists is left exactly as it is, so edits
made in the registry are never overwritten by a re-import. Nothing here changes a ``page_id`` or
a note path; ``migrate v4`` verifies that.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from apiripple.config import SourcesFile
from apiripple.registry.repo import ConflictError, RegistryRepo
from apiripple.registry.urls import host_of
from apiripple.store.db import Store
from apiripple.vault.emit import _sanitize_segment

APS_DOMAIN_ID = "aps"
APS_VAULT_FOLDER = "APS"
APS_ADAPTER = "aps_toc"


def observed_folders(store: Store) -> dict[str, str]:
    """The most common ``APS/<folder>`` in each source's ``page_registry`` note paths."""
    prefix = f"{APS_VAULT_FOLDER}/"
    counts: dict[str, Counter[str]] = {}
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT source_id, note_path FROM page_registry WHERE substr(note_path, 1, ?) = ?",
            (len(prefix), prefix),
        )
        for source_id, note_path in rows:
            parts = note_path.split("/")
            if len(parts) > 2:
                counts.setdefault(source_id, Counter())[parts[1]] += 1
    return {sid: c.most_common(1)[0][0] for sid, c in counts.items()}


@dataclass
class ImportResult:
    domain_created: bool = False
    created: list[str] = field(default_factory=list)
    existing: list[str] = field(default_factory=list)
    collisions: list[str] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return self.domain_created or bool(self.created)


def import_aps_sources(
    store: Store, sources: SourcesFile, *, dry_run: bool = False
) -> ImportResult:
    repo = RegistryRepo(store)
    result = ImportResult()
    domain = repo.get_domain(APS_DOMAIN_ID)
    if not domain:
        result.domain_created = True
        if not dry_run:
            repo.create_domain(
                APS_DOMAIN_ID,
                "Autodesk Platform Services",
                APS_VAULT_FOLDER,
                description="Imported from sources.yaml",
                tags=["autodesk"],
            )
    hosts = sorted(
        {host_of(u) for u in (sources.toc_base_url, sources.page_base_url, sources.portal_base_url)}
    )
    config = {
        "toc_base_url": sources.toc_base_url,
        "page_base_url": sources.page_base_url,
        "portal_base_url": sources.portal_base_url,
    }
    folders = observed_folders(store)
    for src in sources.sources:
        if repo.get_source(src.id):
            result.existing.append(src.id)
            continue
        if dry_run:
            result.created.append(src.id)
            continue
        try:
            repo.create_source(
                src.id,
                APS_DOMAIN_ID,
                src.title,
                APS_ADAPTER,
                folders.get(src.id) or _sanitize_segment(src.title),
                adapter_config=config,
                allowed_hosts=hosts,
                scope=src.scope,
                enabled=src.enabled,
            )
        except ConflictError:
            result.collisions.append(src.id)
            continue
        repo.add_target(
            src.id,
            "toc",
            f"{sources.toc_base_url.rstrip('/')}/{src.id}.json",
            label=src.title,
        )
        result.created.append(src.id)
    return result
