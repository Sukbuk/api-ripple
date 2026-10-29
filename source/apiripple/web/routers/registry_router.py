"""Domains, sources and targets (A2). Mounted under ``/api/registry`` until the A4 cut-over."""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from apiripple.adapters.registry import TARGET_ROLES, list_adapter_kinds
from apiripple.config import get_settings
from apiripple.registry.config_io import export_registry, import_registry
from apiripple.registry.repo import RegistryError, RegistryRepo
from apiripple.registry.schedule import validate_schedule
from apiripple.registry.urls import HostNotAllowedError, canonicalize_url, host_allowed, host_of
from apiripple.store.db import Store
from apiripple.web.schemas import (
    AdapterInfo,
    DomainRecord,
    ImportReportModel,
    RegistrySourceRecord,
    TargetRecord,
)

router = APIRouter(prefix="/api/registry", tags=["registry"])

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_FOLDER_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]|^\.+$')


def _repo() -> RegistryRepo:
    return RegistryRepo(Store(get_settings().db_path()))


def _slug(value: str, what: str) -> str:
    if not _SLUG_RE.match(value):
        raise RegistryError(f"{what} must match {_SLUG_RE.pattern}")
    return value


def _folder(value: str, what: str) -> str:
    value = value.strip()
    if not value or len(value) > 120 or _FOLDER_BAD.search(value):
        raise RegistryError(f"{what} is not a safe folder name")
    return value


class DomainCreate(BaseModel):
    id: str
    display_name: str = Field(min_length=1, max_length=120)
    vault_folder: str
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    schedule: dict[str, Any] | None = None


class DomainPatch(BaseModel):
    revision: int
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None
    tags: list[str] | None = None
    schedule: dict[str, Any] | None = None
    enabled: bool | None = None


class RegistrySourceCreate(BaseModel):
    id: str
    display_name: str = Field(min_length=1, max_length=120)
    adapter: str
    vault_subfolder: str
    adapter_config: dict[str, Any] = Field(default_factory=dict)
    allowed_hosts: list[str] = Field(default_factory=list)
    schedule: dict[str, Any] | None = None
    enabled: bool = False


class RegistrySourcePatch(BaseModel):
    revision: int
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    adapter_config: dict[str, Any] | None = None
    allowed_hosts: list[str] | None = None
    schedule: dict[str, Any] | None = None
    enabled: bool | None = None


class ConfigImport(BaseModel):
    text: str = Field(max_length=2_000_000)


class TargetCreate(BaseModel):
    role: str
    url: str = Field(min_length=1, max_length=2048)
    label: str = ""


def _changes(body: BaseModel) -> dict[str, Any]:
    changes = body.model_dump(exclude={"revision"}, exclude_unset=True)
    if "schedule" in changes:
        changes["schedule"] = validate_schedule(changes["schedule"])
    return changes


@router.get("/adapters", response_model=list[AdapterInfo])
def list_adapters() -> list[AdapterInfo]:
    return [
        AdapterInfo(kind=k, target_roles=list(TARGET_ROLES.get(k, ())))
        for k in list_adapter_kinds()
    ]


@router.get("/domains", response_model=list[DomainRecord])
def list_domains(include_archived: bool = False) -> list[dict[str, Any]]:
    return _repo().list_domains(include_archived=include_archived)


@router.post("/domains", response_model=DomainRecord, status_code=201)
def create_domain(body: DomainCreate) -> dict[str, Any]:
    return _repo().create_domain(
        _slug(body.id, "Domain id"),
        body.display_name,
        _folder(body.vault_folder, "Vault folder"),
        description=body.description,
        tags=body.tags,
        schedule=validate_schedule(body.schedule),
    )


@router.get("/domains/{domain_id}", response_model=DomainRecord)
def get_domain(domain_id: str) -> dict[str, Any]:
    return _repo().require_domain(domain_id)


@router.patch("/domains/{domain_id}", response_model=DomainRecord)
def patch_domain(domain_id: str, body: DomainPatch) -> dict[str, Any]:
    return _repo().update_domain(domain_id, body.revision, _changes(body))


@router.post("/domains/{domain_id}/archive", response_model=DomainRecord)
def archive_domain(domain_id: str) -> dict[str, Any]:
    return _repo().set_domain_archived(domain_id, True)


@router.post("/domains/{domain_id}/restore", response_model=DomainRecord)
def restore_domain(domain_id: str) -> dict[str, Any]:
    return _repo().set_domain_archived(domain_id, False)


@router.get("/domains/{domain_id}/sources", response_model=list[RegistrySourceRecord])
def list_domain_sources(domain_id: str, include_archived: bool = False) -> list[dict[str, Any]]:
    repo = _repo()
    repo.require_domain(domain_id)
    return repo.list_sources(domain_id=domain_id, include_archived=include_archived)


@router.post("/domains/{domain_id}/sources", response_model=RegistrySourceRecord, status_code=201)
def create_source(domain_id: str, body: RegistrySourceCreate) -> dict[str, Any]:
    if body.adapter not in list_adapter_kinds():
        raise RegistryError(f"Unknown adapter: {body.adapter}")
    return _repo().create_source(
        _slug(body.id, "Source id"),
        domain_id,
        body.display_name,
        body.adapter,
        _folder(body.vault_subfolder, "Vault subfolder"),
        adapter_config=body.adapter_config,
        allowed_hosts=body.allowed_hosts,
        schedule=validate_schedule(body.schedule),
        enabled=body.enabled,
    )


@router.get("/sources", response_model=list[RegistrySourceRecord])
def list_sources(include_archived: bool = False) -> list[dict[str, Any]]:
    return _repo().list_sources(include_archived=include_archived)


@router.get("/sources/{source_id}", response_model=RegistrySourceRecord)
def get_source(source_id: str) -> dict[str, Any]:
    return _repo().require_source(source_id)


@router.patch("/sources/{source_id}", response_model=RegistrySourceRecord)
def patch_source(source_id: str, body: RegistrySourcePatch) -> dict[str, Any]:
    return _repo().update_source(source_id, body.revision, _changes(body))


@router.post("/sources/{source_id}/archive", response_model=RegistrySourceRecord)
def archive_source(source_id: str) -> dict[str, Any]:
    return _repo().set_source_archived(source_id, True)


@router.post("/sources/{source_id}/restore", response_model=RegistrySourceRecord)
def restore_source(source_id: str) -> dict[str, Any]:
    return _repo().set_source_archived(source_id, False)


@router.get("/sources/{source_id}/targets", response_model=list[TargetRecord])
def list_targets(source_id: str) -> list[dict[str, Any]]:
    repo = _repo()
    repo.require_source(source_id)
    return repo.list_targets(source_id)


@router.post("/sources/{source_id}/targets", response_model=TargetRecord, status_code=201)
def add_target(source_id: str, body: TargetCreate) -> dict[str, Any]:
    repo = _repo()
    source = repo.require_source(source_id)
    roles = TARGET_ROLES.get(source["adapter"], ())
    if roles and body.role not in roles:
        raise RegistryError(f"Role must be one of: {', '.join(roles)}")
    canonicalize_url(body.url)
    host = host_of(body.url)
    if not host_allowed(host, source["allowed_hosts"]):
        raise HostNotAllowedError(
            f"{host} is not an allowed host for this source; confirm it on the source first"
        )
    return repo.add_target(source_id, body.role, body.url, label=body.label)


@router.delete("/sources/{source_id}/targets/{target_id}", status_code=204)
def delete_target(source_id: str, target_id: int) -> None:
    _repo().delete_target(source_id, target_id)


@router.get("/config/export", response_class=PlainTextResponse)
def config_export() -> str:
    return export_registry(_repo())


@router.post("/config/import", response_model=ImportReportModel)
def config_import(body: ConfigImport, dry_run: bool = True) -> Any:
    """Create-only import. Dry run by default; never grants hosts and never prunes."""
    return import_registry(_repo(), body.text, dry_run=dry_run)
