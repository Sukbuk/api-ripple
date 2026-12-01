"""Domains, sources and targets (A2). Mounted under ``/api/registry`` until the A4 cut-over."""

from __future__ import annotations

import logging
import re
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from apiripple.adapters.registry import TARGET_ROLES, list_adapter_kinds
from apiripple.adapters.url_list import MAX_PAGES
from apiripple.config import get_settings
from apiripple.discovery.site_links import (
    MAX_OPEN,
    DiscoverySettings,
    ScanReport,
    domain_fence,
    scan_domain,
    settings_of,
)
from apiripple.features import discovery_enabled
from apiripple.registry.config_io import export_registry, import_registry
from apiripple.registry.repo import RegistryError, RegistryRepo
from apiripple.registry.schedule import preview_fire_times, validate_schedule
from apiripple.registry.spec import eligible_source_ids, ineligible_reason
from apiripple.registry.urls import HostNotAllowedError, canonicalize_url, host_allowed, host_of
from apiripple.store.db import Store
from apiripple.web.jobs import enqueue_job
from apiripple.web.schemas import (
    AdapterInfo,
    DiscoveryStatus,
    DocumentsPage,
    DomainOverview,
    DomainRecord,
    DriftReport,
    EffectiveScheduleRecord,
    GlobalOverview,
    ImportReportModel,
    RegistrySearch,
    RegistrySourceRecord,
    RunDetail,
    RunRow,
    RunSummary,
    SchedulePreview,
    SchedulePreviewRequest,
    SourceCandidateRecord,
    SourceOverview,
    SourcePreview,
    SourcePreviewRequest,
    SyncQueued,
    SyncSkip,
    TargetRecord,
)

router = APIRouter(prefix="/api/registry", tags=["registry"])

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_FOLDER_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]|^\.+$')


def _repo() -> RegistryRepo:
    return RegistryRepo(Store(get_settings().db_path()))


def _reschedule(source_id: str | None = None) -> None:
    """Bring the timers in line with a registry change. Never fails the request."""
    from apiripple.web import scheduler

    try:
        if source_id is None:
            scheduler.rebuild_jobs()
        else:
            scheduler.reschedule_source(source_id)
    except Exception:  # noqa: BLE001
        logging.getLogger(__name__).exception("Rescheduling failed")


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
    discovery: DiscoverySettings | None = None
    enabled: bool | None = None


class CandidateReview(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=MAX_OPEN)
    action: Literal["accept", "dismiss"]
    source_id: str | None = Field(default=None, max_length=64)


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


def _require_runnable(repo: RegistryRepo, source_id: str, changes: dict[str, Any]) -> None:
    """A source may be enabled only when its adapter accepts its config and it has a target.
    No network access: the wizard's preview is where the targets are actually read."""
    import dataclasses

    from apiripple.adapters.registry import get_adapter
    from apiripple.registry.spec import load_source_spec

    spec = load_source_spec(repo, source_id)
    merged = {k: v for k, v in changes.items() if k in ("adapter_config", "allowed_hosts")}
    if "allowed_hosts" in merged:
        merged["allowed_hosts"] = tuple(merged["allowed_hosts"])
    spec = dataclasses.replace(spec, **merged)
    problems = [
        f"{i.field}: {i.message}"
        for i in get_adapter(spec.adapter).validate(spec)
        if i.level == "error"
    ]
    if not spec.targets_for(get_adapter(spec.adapter).target_roles[0]):
        problems.append("targets: add at least one enabled target")
    if problems:
        raise RegistryError("Cannot enable this source: " + "; ".join(problems))


def _changes(body: BaseModel) -> dict[str, Any]:
    changes = body.model_dump(exclude={"revision"}, exclude_unset=True)
    if "schedule" in changes:
        changes["schedule"] = validate_schedule(changes["schedule"])
    return changes


@router.get("/adapters", response_model=list[AdapterInfo])
def list_adapters() -> list[AdapterInfo]:
    from apiripple.adapters.registry import get_adapter

    out = []
    for kind in list_adapter_kinds():
        adapter = get_adapter(kind)
        out.append(
            AdapterInfo(
                kind=kind,
                target_roles=list(TARGET_ROLES.get(kind, ())),
                title=getattr(adapter, "title", kind),
                summary=getattr(adapter, "summary", ""),
                max_targets=adapter.capabilities.max_targets,
                bundle=adapter.capabilities.bundle,
            )
        )
    return out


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
    changes = _changes(body)
    if "discovery" in changes:
        _discovery_guard()
    updated = _repo().update_domain(domain_id, body.revision, changes)
    _reschedule()
    return updated


def _discovery_guard() -> None:
    if not discovery_enabled():
        raise HTTPException(status_code=403, detail="Page discovery is disabled")


@router.get("/domains/{domain_id}/discovery", response_model=DiscoveryStatus)
def discovery_status(domain_id: str) -> dict[str, Any]:
    """The domain's discovery settings, the default fence of each Web pages source, and the last
    scan. Reading it never scans."""
    _discovery_guard()
    repo = _repo()
    domain = repo.require_domain(domain_id)
    return {
        "settings": settings_of(domain),
        "fence": [vars(f) for f in domain_fence(repo, domain_id)],
        "last_scan": domain["last_scan"],
        "open_count": len(repo.list_candidates(domain_id, limit=MAX_OPEN)),
        "web_sources": sum(
            1 for s in repo.list_sources(domain_id=domain_id) if s["adapter"] == "url_list"
        ),
    }


@router.post("/domains/{domain_id}/discovery/scan", response_model=ScanReport)
def discovery_scan(domain_id: str) -> ScanReport:
    """Suggest pages linked from the domain's tracked Web pages. Reads stored HTML only."""
    _discovery_guard()
    settings = get_settings()
    return scan_domain(Store(settings.db_path()), settings, domain_id)


@router.get("/domains/{domain_id}/candidates", response_model=list[SourceCandidateRecord])
def list_candidates(
    domain_id: str,
    status: Literal["open", "accepted", "dismissed"] = "open",
    limit: int = Query(default=MAX_OPEN, ge=1, le=500),
) -> list[dict[str, Any]]:
    _discovery_guard()
    repo = _repo()
    repo.require_domain(domain_id)
    return repo.list_candidates(domain_id, status=status, limit=limit)


@router.post("/candidates/review", response_model=list[SourceCandidateRecord])
def review_candidates(body: CandidateReview) -> list[dict[str, Any]]:
    """Accept (each URL becomes a page of its source) or dismiss for good. All or nothing."""
    _discovery_guard()
    return _repo().review_candidates(
        body.ids, body.action, source_id=body.source_id, max_targets=MAX_PAGES
    )


@router.post("/domains/{domain_id}/archive", response_model=DomainRecord)
def archive_domain(domain_id: str) -> dict[str, Any]:
    archived = _repo().set_domain_archived(domain_id, True)
    _reschedule()
    return archived


@router.post("/domains/{domain_id}/restore", response_model=DomainRecord)
def restore_domain(domain_id: str) -> dict[str, Any]:
    restored = _repo().set_domain_archived(domain_id, False)
    _reschedule()
    return restored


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


@router.post("/sources/preview", response_model=SourcePreview)
async def preview_new_source(body: SourcePreviewRequest) -> dict[str, Any]:
    """Read the targets once, under the hosts the user consented to, and report what it would hold.
    Nothing is saved."""
    from dataclasses import asdict

    from apiripple.registry.preview import preview_source

    result = await preview_source(
        get_settings(),
        adapter=body.adapter,
        adapter_config=body.adapter_config,
        targets=[t.model_dump() for t in body.targets],
        allowed_hosts=body.allowed_hosts,
    )
    return asdict(result)


@router.get("/sources", response_model=list[RegistrySourceRecord])
def list_sources(include_archived: bool = False) -> list[dict[str, Any]]:
    return _repo().list_sources(include_archived=include_archived)


@router.get("/sources/{source_id}", response_model=RegistrySourceRecord)
def get_source(source_id: str) -> dict[str, Any]:
    return _repo().require_source(source_id)


@router.patch("/sources/{source_id}", response_model=RegistrySourceRecord)
def patch_source(source_id: str, body: RegistrySourcePatch) -> dict[str, Any]:
    repo = _repo()
    changes = _changes(body)
    if changes.get("enabled"):
        _require_runnable(repo, source_id, changes)
    updated = repo.update_source(source_id, body.revision, changes)
    _reschedule(source_id)
    return updated


@router.post("/sources/{source_id}/archive", response_model=RegistrySourceRecord)
def archive_source(source_id: str) -> dict[str, Any]:
    archived = _repo().set_source_archived(source_id, True)
    _reschedule(source_id)
    return archived


@router.post("/sources/{source_id}/restore", response_model=RegistrySourceRecord)
def restore_source(source_id: str) -> dict[str, Any]:
    restored = _repo().set_source_archived(source_id, False)
    _reschedule(source_id)
    return restored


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


async def _queue_source(source_id: str) -> SyncSkip | None:
    """Queue one run; return why it was skipped, or ``None`` when it is queued."""
    from apiripple.sync_lock import SourceBusyError

    reason = ineligible_reason(_repo(), source_id)
    if reason:
        return SyncSkip(source_id=source_id, reason=reason)
    try:
        await enqueue_job("sync", {"sources": [source_id], "trigger": "manual"})
    except SourceBusyError as exc:
        return SyncSkip(source_id=source_id, reason=f"SOURCE_BUSY (run {exc.active_run_id})")
    return None


@router.post("/sources/{source_id}/sync", response_model=SyncQueued, status_code=202)
async def sync_source(source_id: str) -> SyncQueued:
    _repo().require_source(source_id)
    skipped = await _queue_source(source_id)
    return SyncQueued(queued=[] if skipped else [source_id], skipped=[skipped] if skipped else [])


@router.post("/domains/{domain_id}/sync", response_model=SyncQueued, status_code=202)
async def sync_domain(domain_id: str) -> SyncQueued:
    """One run per eligible source. Sources that cannot run are listed with the reason."""
    repo = _repo()
    repo.require_domain(domain_id)
    eligible = set(eligible_source_ids(repo))
    queued: list[str] = []
    skipped: list[SyncSkip] = []
    for src in repo.list_sources(domain_id=domain_id):
        if src["id"] not in eligible:
            reason = ineligible_reason(repo, src["id"]) or "ineligible"
            skipped.append(SyncSkip(source_id=src["id"], reason=reason))
            continue
        problem = await _queue_source(src["id"])
        if problem:
            skipped.append(problem)
        else:
            queued.append(src["id"])
    return SyncQueued(queued=queued, skipped=skipped)


@router.get("/domains/{domain_id}/overview", response_model=DomainOverview)
def domain_overview_route(domain_id: str) -> dict[str, Any]:
    from apiripple.registry.overview import domain_overview
    from apiripple.web.scheduler import scheduled_jobs

    return domain_overview(Store(get_settings().db_path()), domain_id, scheduled_jobs())


@router.get("/sources/{source_id}/overview", response_model=SourceOverview)
def source_overview_route(source_id: str) -> dict[str, Any]:
    from apiripple.registry.overview import source_overview
    from apiripple.web.scheduler import scheduled_jobs

    settings = get_settings()
    return source_overview(Store(settings.db_path()), source_id, scheduled_jobs(), settings)


@router.get("/sources/{source_id}/runs", response_model=list[RunSummary])
def source_runs(source_id: str, limit: int = 30) -> list[dict[str, Any]]:
    from apiripple.registry.overview import list_runs

    _repo().require_source(source_id)
    return list_runs(Store(get_settings().db_path()), source_id, limit)


@router.get("/search", response_model=RegistrySearch)
def registry_search(q: str, domain_id: str | None = None, limit: int = 8) -> dict[str, Any]:
    from apiripple.registry.overview_more import search_registry

    return search_registry(Store(get_settings().db_path()), q, domain_id=domain_id, limit=limit)


@router.get("/domains/{domain_id}/drift", response_model=DriftReport)
def domain_drift(domain_id: str) -> dict[str, Any]:
    """Docs against spec for one domain: operations on one side only, and parameter mismatches."""
    from apiripple.registry.drift import build_drift

    return build_drift(Store(get_settings().db_path()), domain_id)


@router.get("/overview", response_model=GlobalOverview)
def global_overview_route() -> dict[str, Any]:
    from apiripple.registry.overview_more import global_overview
    from apiripple.web.scheduler import scheduled_jobs

    return global_overview(Store(get_settings().db_path()), scheduled_jobs())


@router.get("/sources/{source_id}/documents", response_model=DocumentsPage)
def source_documents(
    source_id: str,
    kind: str | None = None,
    q: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    from apiripple.registry.overview_more import list_documents

    _repo().require_source(source_id)
    return list_documents(
        Store(get_settings().db_path()), source_id, kind=kind, q=q, limit=limit, offset=offset
    )


@router.get("/runs", response_model=list[RunRow])
def list_runs_route(limit: int = 50, source_id: str | None = None) -> list[dict[str, Any]]:
    from apiripple.registry.overview_more import list_all_runs

    return list_all_runs(Store(get_settings().db_path()), limit, source_id)


@router.get("/runs/{run_id}", response_model=RunDetail)
def run_detail_route(run_id: int) -> dict[str, Any]:
    from apiripple.registry.overview_more import run_detail

    return run_detail(Store(get_settings().db_path()), run_id)


@router.get("/schedules", response_model=list[EffectiveScheduleRecord])
def list_schedules() -> list[dict[str, Any]]:
    """Each eligible source's effective schedule, where it comes from and its next run."""
    from apiripple.web.scheduler import scheduled_jobs

    return scheduled_jobs()


@router.post("/schedules/preview", response_model=SchedulePreview)
def preview_schedule(body: SchedulePreviewRequest) -> dict[str, Any]:
    schedule = validate_schedule(body.schedule)
    if schedule is None or schedule["mode"] == "disabled":
        raise RegistryError("A disabled schedule has no fire times")
    return {"schedule": schedule, "fire_times": preview_fire_times(schedule, body.count)}


@router.get("/config/export", response_class=PlainTextResponse)
def config_export() -> str:
    return export_registry(_repo())


@router.post("/config/import", response_model=ImportReportModel)
def config_import(body: ConfigImport, dry_run: bool = True) -> Any:
    """Create-only import. Dry run by default; never grants hosts and never prunes."""
    return import_registry(_repo(), body.text, dry_run=dry_run)
