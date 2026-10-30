"""Registry export and import as YAML (``schema_version: 1``).

Export has no secrets. Import is create-only: it never changes or deletes what exists, creates
sources disabled, and never grants a host. A target whose host the source has not already
consented to is reported under ``needs_host_consent`` and skipped, so a shared file cannot point
a source at a new host (docs/plan/v4/32 section 8).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import yaml

from apiripple.adapters.registry import list_adapter_kinds
from apiripple.registry.repo import ConflictError, RegistryError, RegistryRepo
from apiripple.registry.schedule import validate_schedule
from apiripple.registry.urls import UnsafeUrlError, canonicalize_url, host_allowed, host_of

SCHEMA_VERSION = 1


@dataclass
class ImportReport:
    domains_created: list[str] = field(default_factory=list)
    sources_created: list[str] = field(default_factory=list)
    targets_created: int = 0
    skipped_existing: list[str] = field(default_factory=list)
    needs_host_consent: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def export_registry(repo: RegistryRepo) -> str:
    domains = []
    for dom in repo.list_domains():
        sources = []
        for src in repo.list_sources(domain_id=dom["id"]):
            sources.append(
                {
                    "id": src["id"],
                    "display_name": src["display_name"],
                    "adapter": src["adapter"],
                    "vault_subfolder": src["vault_subfolder"],
                    "enabled": src["enabled"],
                    "adapter_config": src["adapter_config"],
                    "schedule": src["schedule"],
                    "allowed_hosts": src["allowed_hosts"],
                    "targets": [
                        {"role": t["role"], "url": t["url"], "label": t["label"]}
                        for t in repo.list_targets(src["id"])
                    ],
                }
            )
        domains.append(
            {
                "id": dom["id"],
                "display_name": dom["display_name"],
                "description": dom["description"],
                "tags": dom["tags"],
                "vault_folder": dom["vault_folder"],
                "schedule": dom["schedule"],
                "sources": sources,
            }
        )
    return yaml.safe_dump(
        {"schema_version": SCHEMA_VERSION, "domains": domains}, sort_keys=False, allow_unicode=True
    )


def import_registry(repo: RegistryRepo, text: str, *, dry_run: bool = True) -> ImportReport:
    report = ImportReport()
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise RegistryError(f"Not valid YAML: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
        raise RegistryError(f"Expected a mapping with schema_version: {SCHEMA_VERSION}")
    kinds = set(list_adapter_kinds())
    for dom in data.get("domains") or []:
        _import_domain(repo, dom, kinds, report, dry_run)
    return report


def _import_domain(
    repo: RegistryRepo, dom: dict[str, Any], kinds: set[str], report: ImportReport, dry_run: bool
) -> None:
    did = str(dom.get("id", ""))
    try:
        if repo.get_domain(did):
            report.skipped_existing.append(did)
        else:
            if not dry_run:
                repo.create_domain(
                    did,
                    str(dom["display_name"]),
                    str(dom["vault_folder"]),
                    description=str(dom.get("description") or ""),
                    tags=list(dom.get("tags") or []),
                    schedule=validate_schedule(dom.get("schedule")),
                )
            else:
                validate_schedule(dom.get("schedule"))
            report.domains_created.append(did)
    except (RegistryError, KeyError, TypeError) as exc:
        report.errors.append(f"domain {did}: {exc}")
        return
    for src in dom.get("sources") or []:
        _import_source(repo, did, src, kinds, report, dry_run)


def _import_source(
    repo: RegistryRepo,
    domain_id: str,
    src: dict[str, Any],
    kinds: set[str],
    report: ImportReport,
    dry_run: bool,
) -> None:
    sid = str(src.get("id", ""))
    try:
        existing = repo.get_source(sid)
        if existing:
            report.skipped_existing.append(sid)
            allowed = existing["allowed_hosts"]
        else:
            if src.get("adapter") not in kinds:
                raise RegistryError(f"unknown adapter {src.get('adapter')!r}")
            validate_schedule(src.get("schedule"))
            allowed = []
            if not dry_run:
                repo.create_source(
                    sid,
                    domain_id,
                    str(src["display_name"]),
                    str(src["adapter"]),
                    str(src["vault_subfolder"]),
                    adapter_config=dict(src.get("adapter_config") or {}),
                    schedule=validate_schedule(src.get("schedule")),
                    enabled=False,
                )
            report.sources_created.append(sid)
    except (RegistryError, ConflictError, UnsafeUrlError, KeyError, TypeError) as exc:
        report.errors.append(f"source {sid}: {exc}")
        return
    for target in src.get("targets") or []:
        _import_target(repo, sid, target, allowed, report, dry_run)


def _import_target(
    repo: RegistryRepo,
    sid: str,
    target: dict[str, Any],
    allowed: list[str],
    report: ImportReport,
    dry_run: bool,
) -> None:
    """One bad target is reported and skipped; it never drops the source's other targets."""
    try:
        url = str(target["url"])
        canonicalize_url(url)
        if not host_allowed(host_of(url), allowed):
            report.needs_host_consent.append(f"{sid}: {host_of(url)}")
            return
        if not dry_run:
            repo.add_target(sid, str(target["role"]), url, label=str(target.get("label") or ""))
        report.targets_created += 1
    except (RegistryError, UnsafeUrlError, KeyError, TypeError) as exc:
        report.errors.append(f"target of {sid}: {exc}")
