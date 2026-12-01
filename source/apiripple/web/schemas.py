"""Response models for the routes the web client consumes.

These are the source of the generated TypeScript types (`npm run generate:api`),
so a field added here shows up in the client and a field removed here fails
the typecheck.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from apiripple.discovery.site_links import DiscoverySettings, ScanReport


class ChangeDetail(BaseModel):
    message: str | None = None
    severity: str | None = None
    path: str | None = None
    before: Any = None
    after: Any = None
    event: str | None = None
    origin: str | None = None
    rule: str | None = None
    detector: str | None = None


class CustomerRecord(BaseModel):
    id: str
    name: str
    source_ids: list[str] = Field(default_factory=list)
    manifest: dict[str, Any] = Field(default_factory=dict)
    created_at: str
    updated_at: str


class ChangeRecord(BaseModel):
    id: int
    run_id: int
    page_key: str
    page_id: str | None = None
    note_path: str | None = None
    change_type: str
    detail: ChangeDetail
    display_name: str | None = None
    portal_url: str | None = None
    source_id: str | None = None
    run_started_at: str | None = None
    run_finished_at: str | None = None
    operation: str | None = None
    technical_risk: str = "unknown"
    risk_basis: str | None = None
    detector: str | None = None
    entity_ref: str | None = None
    before_version_id: int | None = None
    after_version_id: int | None = None
    review_status: str = "new"
    review_reason: str | None = None
    insight_note: str | None = None


class ChangesPage(BaseModel):
    items: list[ChangeRecord]
    total: int
    limit: int
    offset: int


class ChangesSummary(BaseModel):
    total: int
    by_category: dict[str, int]
    by_severity: dict[str, int]
    from_run_id: int | None = None
    to_run_id: int | None = None


class PageVersion(BaseModel):
    id: int
    page_id: str
    version_no: int
    run_id: int | None = None
    created_at: str | None = None
    content_hash: str | None = None
    normalized_hash: str | None = None
    render_version: str | None = None


class PageVersions(BaseModel):
    page_id: str
    versions: list[PageVersion]


class PageVersionDiff(BaseModel):
    page_id: str
    from_version: int
    to_version: int
    unified_diff: str
    markdown_before: str
    markdown_after: str


class SourceRecord(BaseModel):
    id: str
    title: str
    enabled: bool
    scope: dict[str, Any] | None = None


class ResolvePreviewItem(BaseModel):
    title: str | None = None
    page_key: str | None = None


class ResolveTargetResponse(BaseModel):
    source_id: str
    title: str
    scope_kind: str
    node_path: str
    page_count: int
    preview: list[ResolvePreviewItem]
    scope: dict[str, Any]


class JobProgressModel(BaseModel):
    done: float | None = None
    total: float | None = None
    unit: str | None = None
    pct: float | None = None
    overall_pct: float | None = None
    sources_total: int | None = None
    sources_done: int | None = None
    current_source: str | None = None
    eta_s: float | None = None
    message: str | None = None
    phase_key: str | None = None


class JobError(BaseModel):
    code: str | None = None
    message: str | None = None
    hint: str | None = None
    retryable: bool | None = None


class JobRecord(BaseModel):
    id: int
    kind: str
    status: str
    message: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    progress: JobProgressModel = Field(default_factory=JobProgressModel)
    run_id: int | None = None
    cancelled: bool = False
    created_at: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    phase_key: str | None = None
    phase_index: int | None = None
    phase_count: int | None = None
    error: JobError | None = None
    result: dict[str, Any] | None = None


class VaultTreeNode(BaseModel):
    id: str
    path: str
    label: str
    kind: str
    owner: str | None = None
    page_id: str | None = None
    openable: bool = False
    size: int | None = None
    children: list[VaultTreeNode] | None = None


class VaultTreeResponse(BaseModel):
    path: str
    nodes: list[VaultTreeNode]
    total: int
    next_offset: int | None = None
    depth_ignored: bool | None = None


class VaultResolvedLink(BaseModel):
    raw: str
    path: str | None = None


class VaultGeneratedRange(BaseModel):
    start: int
    end: int


class VaultFile(BaseModel):
    path: str
    content: str
    etag: str
    owner: str
    page_id: str | None = None
    frontmatter: dict[str, Any]
    generated: str
    user_region: str
    has_markers: bool
    frontmatter_error: str | None = None
    links: list[VaultResolvedLink] = Field(default_factory=list)
    backlinks: list[str] = Field(default_factory=list)
    backlinks_count: int = 0
    generated_range: VaultGeneratedRange | None = None


class VaultConflict(BaseModel):
    id: int
    note_path: str
    page_id: str | None = None
    detected_at: str
    saved_path: str
    resolved: int


class VaultConflictList(BaseModel):
    items: list[VaultConflict]


class Schedule(BaseModel):
    mode: str
    minutes: int | None = None
    expr: str | None = None
    tz: str | None = None
    jitter_s: int | None = None
    misfire_grace_s: int | None = None


class DomainRecord(BaseModel):
    id: str
    display_name: str
    description: str
    tags: list[str]
    vault_folder: str
    defaults: dict[str, Any]
    schedule: Schedule | None = None
    discovery: DiscoverySettings | None = None
    last_scan: ScanReport | None = None
    enabled: bool
    archived_at: str | None = None
    revision: int
    created_at: str
    updated_at: str


class DiscoveryFence(BaseModel):
    source_id: str
    host: str
    prefix: str


class DiscoveryStatus(BaseModel):
    settings: DiscoverySettings
    fence: list[DiscoveryFence]
    last_scan: ScanReport | None = None
    open_count: int
    web_sources: int


class SourceCandidateRecord(BaseModel):
    id: int
    domain_id: str
    source_id: str
    url: str
    url_canonical: str
    label: str
    inlinks: int
    seen_from: list[str]
    status: str
    first_seen_at: str
    last_seen_at: str
    decided_at: str | None = None


class RegistrySourceRecord(BaseModel):
    id: str
    domain_id: str
    display_name: str
    adapter: str
    adapter_config: dict[str, Any]
    policy: dict[str, Any]
    schedule: Schedule | None = None
    vault_subfolder: str
    allowed_hosts: list[str]
    scope: dict[str, Any] | None = None
    enabled: bool
    archived_at: str | None = None
    revision: int
    created_at: str
    updated_at: str


class TargetRecord(BaseModel):
    id: int
    source_id: str
    role: str
    url: str
    url_canonical: str
    label: str
    enabled: bool
    position: int
    options: dict[str, Any]
    last_check: dict[str, Any] | None = None


class AdapterInfo(BaseModel):
    kind: str
    target_roles: list[str]
    title: str = ""
    summary: str = ""
    max_targets: int = 1
    bundle: bool = False


class ImportReportModel(BaseModel):
    domains_created: list[str]
    sources_created: list[str]
    targets_created: int
    skipped_existing: list[str]
    needs_host_consent: list[str]
    errors: list[str]


class SyncSkip(BaseModel):
    source_id: str
    reason: str


class SyncQueued(BaseModel):
    """Result of "Sync all": one run per eligible source, never a mixed-source result."""

    queued: list[str]
    skipped: list[SyncSkip]


class FireTime(BaseModel):
    at_utc: str
    at_local: str
    utc_offset: str


class SchedulePreviewRequest(BaseModel):
    schedule: dict[str, Any]
    count: int = 3


class SchedulePreview(BaseModel):
    schedule: dict[str, Any]
    fire_times: list[FireTime]


class EffectiveScheduleRecord(BaseModel):
    source_id: str
    schedule: dict[str, Any] | None
    origin: str
    next_run_time: str | None


class RunSummary(BaseModel):
    id: int
    source_id: str | None = None
    trigger: str | None = None
    adapter_version: str | None = None
    started_at: str
    finished_at: str | None = None
    status: str
    pages_total: int | None = None
    pages_ok: int | None = None
    pages_not_modified: int | None = None
    pages_failed: int | None = None
    published: bool = False
    gate: str = ""
    errors: list[str] = []
    # Things worth knowing that did not stop the run, such as "Contract analysis unavailable".
    notices: list[str] = []


class SourceSummary(BaseModel):
    id: str
    display_name: str
    adapter: str
    enabled: bool
    archived: bool
    targets: int
    schedule: dict[str, Any] | None
    schedule_origin: str
    next_run_time: str | None
    health: str  # healthy | warning | failing | never_run | disabled
    last_run_status: str | None
    last_run_at: str | None
    last_success_at: str | None
    documents: int
    changes_7d: int


class DomainKpis(BaseModel):
    sources: int
    enabled: int
    healthy: int
    documents: int
    changes_7d: int
    next_run_time: str | None


class DomainOverview(BaseModel):
    domain: DomainRecord
    sources: list[SourceSummary]
    kpis: DomainKpis
    needs_attention: list[str]


class RecentChange(BaseModel):
    id: int
    run_id: int
    change_type: str
    message: str
    display_name: str | None
    at: str


class PolicyValue(BaseModel):
    key: str
    value: float
    origin: str
    clamped: bool


class SourceOverview(BaseModel):
    source: RegistrySourceRecord
    domain_name: str
    summary: SourceSummary
    targets: list[TargetRecord]
    recent_changes: list[RecentChange]
    runs: list[RunSummary]
    policy: list[PolicyValue]


class PreviewTarget(BaseModel):
    role: str
    url: str


class SourcePreviewRequest(BaseModel):
    adapter: str
    adapter_config: dict[str, Any] = {}
    targets: list[PreviewTarget]
    allowed_hosts: list[str] = []


class SourcePreview(BaseModel):
    ok: bool
    candidates: int
    samples: list[str]
    hosts_required: list[str]
    hosts_allowed: list[str]
    issues: list[str]
    targets_checked: int


class DocumentRow(BaseModel):
    page_id: str
    kind: str | None
    note_path: str | None
    display_name: str | None
    portal_url: str | None
    last_changed: str | None


class DocumentsPage(BaseModel):
    total: int
    kinds: list[str]
    items: list[DocumentRow]


class RunRow(RunSummary):
    source_name: str | None = None


class RunDetail(RunRow):
    config: dict[str, Any] | None = None
    missing: dict[str, Any] = {}
    publish: dict[str, Any] = {}
    cancelled: bool = False
    discovery_failures: list[str] = []


class OverviewTotals(BaseModel):
    domains: int
    sources: int
    enabled: int
    healthy: int
    documents: int
    changes_7d: int
    next_run_time: str | None


class DomainCard(BaseModel):
    id: str
    display_name: str
    sources: int
    enabled: int
    healthy: int
    documents: int
    changes_7d: int
    last_run_at: str | None


class AttentionItem(BaseModel):
    source_id: str
    domain_id: str
    display_name: str
    health: str
    last_run_at: str | None


class SyncHealthSummary(BaseModel):
    state: str
    label: str
    success_ratio: float | None = None
    last_success_at: str | None = None
    last_run_status: str | None = None
    last_run_id: int | None = None


class GlobalOverview(BaseModel):
    totals: OverviewTotals
    domains: list[DomainCard]
    needs_attention: list[AttentionItem]
    activity: list[RunRow]
    first_run: bool
    sync_health: SyncHealthSummary


class SearchSource(BaseModel):
    id: str
    domain_id: str
    display_name: str


class SearchDocument(BaseModel):
    page_id: str
    source_id: str
    domain_id: str
    display_name: str | None


class RegistrySearch(BaseModel):
    sources: list[SearchSource]
    documents: list[SearchDocument]


class DriftCounts(BaseModel):
    spec_operations: int = 0
    docs_operations: int = 0
    matched: int = 0
    spec_only: int = 0
    docs_only: int = 0
    mismatched: int = 0


class DriftOnlyItem(BaseModel):
    operation: str
    source_id: str
    page: str | None = None


class DriftMismatch(BaseModel):
    operation: str
    spec_source_id: str
    docs_source_id: str
    docs_page: str
    notes: list[str]


class DriftReport(BaseModel):
    """Facts only: which side is right is not something the report claims to know."""

    applicable: bool
    reason: str = ""
    spec_sources: list[str] = []
    docs_sources: list[str] = []
    counts: DriftCounts = DriftCounts()
    spec_only: list[DriftOnlyItem] = []
    docs_only: list[DriftOnlyItem] = []
    mismatches: list[DriftMismatch] = []
