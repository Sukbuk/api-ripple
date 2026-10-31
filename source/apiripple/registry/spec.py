"""The runtime view of a registry source: everything a run needs, read once, frozen for the run."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from apiripple.registry.repo import RegistryError, RegistryRepo


@dataclass(frozen=True)
class SourceSpec:
    id: str
    domain_id: str
    display_name: str
    adapter: str
    domain_folder: str
    subfolder: str
    adapter_config: dict[str, Any] = field(default_factory=dict)
    allowed_hosts: tuple[str, ...] = ()
    scope: dict[str, Any] | None = None
    policy: dict[str, Any] = field(default_factory=dict)
    domain_defaults: dict[str, Any] = field(default_factory=dict)
    targets: tuple[dict[str, Any], ...] = ()

    @property
    def root(self) -> str:
        """Vault-relative folder this source owns, e.g. ``APS/Forma APIs``."""
        return f"{self.domain_folder}/{self.subfolder}"

    def targets_for(self, role: str) -> list[dict[str, Any]]:
        return [t for t in self.targets if t["role"] == role and t["enabled"]]


def load_source_spec(repo: RegistryRepo, source_id: str) -> SourceSpec:
    src = repo.require_source(source_id)
    domain = repo.require_domain(src["domain_id"])
    return SourceSpec(
        id=src["id"],
        domain_id=domain["id"],
        display_name=src["display_name"],
        adapter=src["adapter"],
        domain_folder=domain["vault_folder"],
        subfolder=src["vault_subfolder"],
        adapter_config=dict(src["adapter_config"]),
        allowed_hosts=tuple(src["allowed_hosts"]),
        scope=src["scope"],
        policy=dict(src["policy"]),
        domain_defaults=dict(domain["defaults"]),
        targets=tuple(repo.list_targets(source_id)),
    )


def eligible_source_ids(repo: RegistryRepo, only: list[str] | None = None) -> list[str]:
    """Sources a run may start: domain enabled, source enabled, neither archived."""
    domains = {d["id"]: d for d in repo.list_domains()}
    out: list[str] = []
    for src in repo.list_sources():
        domain = domains.get(src["domain_id"])
        if domain is None or not domain["enabled"] or not src["enabled"]:
            continue
        if only is not None and src["id"] not in only:
            continue
        out.append(src["id"])
    return out


def ineligible_reason(repo: RegistryRepo, source_id: str) -> str | None:
    src = repo.get_source(source_id)
    if src is None:
        return "unknown source"
    if src["archived_at"]:
        return "archived"
    if not src["enabled"]:
        return "disabled"
    domain = repo.get_domain(src["domain_id"])
    if domain is None or domain["archived_at"]:
        return "domain archived"
    if not domain["enabled"]:
        return "domain disabled"
    return None


def require_eligible(repo: RegistryRepo, source_id: str) -> None:
    reason = ineligible_reason(repo, source_id)
    if reason:
        raise RegistryError(f"Source {source_id} cannot run: {reason}")
