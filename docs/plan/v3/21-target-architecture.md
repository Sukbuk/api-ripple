# 21 — Target architecture v3: agnostic core, finished data model, team-ready seams

Status: **proposed** · Builds on [v2/11-target-architecture.md](../v2/11-target-architecture.md) (still the reference for the vault contract, protected regions and diff semantics). This doc covers what v3 changes or completes.
Decisions in scope: D-1 local-first and team-ready, D-2 pluggable **sources** and **outputs**, D-3 opt-in AI ([23](23-agents-and-ai.md)).

## 1. Principles

v2 principles 1–6 still hold: the vault is the contract; a note is a pure function of its inputs; identity is stable and content is versioned; writes are manifest-driven; core ≠ extras; seams are typed. v3 adds:

7. **Secure by default.** The safety checks never depend on whether a token is configured ([24 §1](24-production-readiness.md)).
8. **One query layer, many front doors.** REST, CLI, MCP, notifications and digests call the same typed services. Nothing reaches into SQLite directly.
9. **Sources and outputs are plugins with contracts.** The APS CDN and Obsidian become the first implementations of `SourceAdapter` and `Sink`, not special cases.
10. **Runs are isolated per source.** A failing source never blocks or fails the others.
11. **Invariants are tested, not remembered.** Each invariant in §9 has a named test.
12. **Workspace, not repo checkout.** Every path comes from a workspace (`platformdirs` default, or an explicit folder), never from `repo_root`.

## 2. Where the code is today

| v2 target (doc 11) | Today (`a7645a7`) | v3 action |
|---|---|---|
| `page_id` identity everywhere | `page_id` is stored, but `page_key = sha(source_id:cdn_source)` still keys `pages`, `snapshots` and diff lookups (`pipeline/page.py` `latest_snapshot(key)`); the graph reads `snapshots` (GRAPH-1) | Finish the cut-over (§5) |
| Version stage, diff against the previous version | Diff runs against `latest_snapshot(page_key)`, not the previous `page_versions` row | Diff from `page_versions` (§5) |
| No staging folder, no swap; manifest writer | Staging dir is wiped and rebuilt each run, then `atomic_swap_staging` → `build_plan` (`pipeline/sync_service.py`) | Direct per-sink plan/apply (§7) |
| Vault notes adopted with markers | v1 notes have no `page_id` and no manifest row, so they are skipped forever (`vault/writer.py` `_should_skip_existing_path`, VAULT-1) | Adoption migration (§5.3) |
| Per-source discovery completeness | Any TOC failure ⇒ whole run `failed`, vault swap skipped for all sources | Per-source outcomes (§6) |
| Graph as optional plugin | Graph libs are hard imports in core paths (GRAPH-10, PLAT-11) | Plugin entry points + lazy imports (§10) |
| Typed API | 0 response models (PLAT-7) | Typed services + response models ([24 §3](24-production-readiness.md)) |

## 3. Layered view

```
            ┌──────────────── Interfaces ────────────────┐
            │  Web UI   REST /api/v1   CLI   MCP   Feeds  │   ← all typed, all call services
            └────────────────────┬───────────────────────┘
                                 │
            ┌──────────── Query & command services ──────┐
            │ Pages · Changes · Search · Relationships    │
            │ Sources/Targets · Jobs/Schedule · Vault ops │
            └───────┬─────────────────────────┬──────────┘
                    │                         │
   ┌────── Pipeline (jobs) ───────┐   ┌──── Outputs (sinks) ────┐
   │ resolve → discover → fetch   │   │ obsidian_vault (edit)    │
   │ → parse → version → diff     │──►│ markdown_tree, llms,     │
   │ → relate → render → plan/    │   │ jsonl, openapi, skill    │
   │   apply per sink → notify    │   └──────────────────────────┘
   └───────┬──────────────────────┘
           │ SourceAdapter registry: aps_toc · openapi · feed · packages · (html_site, git_markdown)
   ┌───────▼──────────────────────────────────────────────────────┐
   │ Store: repositories over SQLite (WAL, one pool, migrations)   │
   │ documents · page_versions · pages · changes · relations ·     │
   │ runs · jobs · manifests(per sink) · note_index · settings     │
   └──────────────────────────────────────────────────────────────┘
```

## 4. Canonical document model

`PageDocument` (`parse/models.py`) is APS-shaped: `cdn_source`, `portal_url`, `api_title`, `sdk_members`. v3 introduces a source-neutral `Document` and keeps APS fields in a typed extension, so existing renders stay byte-compatible.

```python
class Operation(BaseModel):            # mirrors the OpenAPI Operation object
    method: str; path_template: str    # normalised: ":id" and "{id}" -> "{id}"
    summary: str = ""; description: str = ""
    params: list[Param]                # in: path|query|header|cookie; name; type; required; description
    request_body: Body | None          # content_type, fields (nested paths), is_array
    responses: dict[str, Response]     # code -> description + fields
    security_scopes: list[str]; auth_context: str = ""; deprecated: bool = False
    samples: list[Sample]              # kind (request|response), language, label, content

class Document(BaseModel):
    doc_id: str                        # stable; = page_id for APS ("acc_v1:reference/http/…")
    source_id: str; adapter: str       # "aps_toc", "openapi", …
    kind: DocKind                      # endpoint | guide | sdk_member | graphql_type | changelog_entry
                                       # | announcement | package_release
    title: str; breadcrumb: list[str]; canonical_url: str
    body_md: str                       # prose, always stored (fixes the lossy-snapshot class of bugs)
    operation: Operation | None
    members: list[SdkMember] = []      # SDK classes/enums
    links: list[Link]; assets: list[Asset]
    provenance: Provenance             # adapter, parser_version, fetched_at, raw_hash
    ext: dict[str, Any]                # adapter extension, e.g. ext["aps"] = {cdn_source, portal_url, api_title, doc_version}
    normalized_hash: str               # computed by the version stage, adapter-specific normaliser
```

- `HttpEndpoint` maps 1:1 onto `Operation` (headers and URI parameters become `params` with `in`, response bodies become `responses`). One converter lets docs-derived and spec-derived endpoints share the diff engine, the severity rules (aligned with oasdiff rule IDs and Google AIP-180 — see [findings/research-landscape.md](findings/research-landscape.md)), the docs-vs-spec drift report and the OpenAPI exporter.
- One fetch may produce many documents: an OpenAPI spec yields one document per operation, and a changelog page yields one per dated entry.
- `documents.model_json` stores the full `Document`, so no render path can lose fields again.

## 5. Finishing the v2 data model (prerequisite for everything else)

### 5.1 Identity cut-over

1. `pages` gets `page_id` as its primary key. `page_key` becomes a nullable legacy column, and `cdn_source` a mutable attribute.
2. The diff base is the **previous `page_versions` row for the same `page_id`**, never `latest_snapshot(page_key)`.
3. The 304 and fetch-failure paths render from `documents` via `pages.current_version_id`.
4. `snapshots` becomes read-only, is used by the migration only, and is dropped once migration verification passes. It is the bulk of the 324 MB DB; see findings/pipeline.md for sizes.
5. The graph projection reads `documents` and `page_versions` (GRAPH-1).

### 5.2 Parser- and render-version re-derivation

When `PARSER_VERSION` or `RENDER_VERSION` changes, a `reparse` job (raw HTML → documents → versions tagged `origin=tool`) runs before the next sync's render stage. This fixes stored documents that still hold old-parser output (glued status codes and other cases in findings/pipeline.md). Startup shows "content format update pending" until it has run.

### 5.3 Vault adoption

The existing vault holds v1 renders. Adoption runs in this order, and every step is idempotent and previewable:

`backup → reparse raw → render v3 → vault adopt --dry-run (report: adopt N, conflict M, user-owned K) → adopt → reindex → verify`

Adoption rule: a file at a tool-planned path whose content matches a known v1 or v2 render of that page (by `content_hash`, or frontmatter `cdn_source`/`portal_url` match) is adopted as tool-owned with empty user region. A file that doesn't match becomes a conflict copy plus a fresh tool note. Anything else is user-owned. Details are in findings/vault.md (VAULT-1, VAULT-3).

### 5.4 Indexes

`note_index`, FTS and `note_links` are maintained on **every** write (sync, API, watcher), plus a `vault reindex` job for backfill (VAULT-11, GRAPH-6). Indexing runs in batched transactions (VAULT-12).

## 6. Sources: the `SourceAdapter` contract

```python
class SourceAdapter(Protocol):
    kind: ClassVar[str]                               # registry key
    config_model: ClassVar[type[BaseModel]]           # validates the source's YAML block
    def claims(self, url: str) -> bool: ...           # "Add from URL" routing
    def resolve(self, url_or_id: str) -> ResolvedTarget | None   # source | subtree | page + preview
    def discover(self, spec: SourceSpec, scope: Scope) -> Discovery   # entries, complete: bool, warnings
    def fetch(self, entry: Entry, validators: Validators) -> FetchResult  # ok | not_modified | gone | failed
    def parse(self, entry: Entry, raw: bytes, meta: FetchMeta) -> list[Document]
    def normalize(self, doc: Document) -> str         # input to normalized_hash (adapter-specific noise removal)
    fetch_policy: FetchPolicy                         # allowed hosts, rate, concurrency, redirects, size cap
```

- **Registry:** entry points in group `tas_sync.sources`. Built-ins register the same way, so third-party adapters are possible without forking.
- **Config (backward compatible):** a `sources.yaml` entry gains `adapter:` (default `aps_toc`) and an adapter-specific `options:` block. The current top-level `toc_base_url`/`page_base_url`/`portal_base_url` become the `aps_toc` defaults. The file has `version: 3`; v2 files load unchanged.
- **Fetch policy is the SSRF boundary** (SEC-4). Each adapter declares allowed hosts. Redirects are re-checked against the allowlist. Private and loopback IP ranges are blocked unless a source opts in explicitly. Response size is capped.

| Adapter | Phase | discover | parse → documents | Notes |
|---|---|---|---|---|
| `aps_toc` | refactor (M3) | TOC JSON walk | HTTP reference, guide, SDK, GraphQL, changelog | Invariant: re-resolve `cdn_source` from the *current* TOC every run (old slugs serve stale content) |
| `openapi` | M8 | spec URLs or a git tree (e.g. `autodesk-platform-services/aps-sdk-openapi`) | one `endpoint` document per operation | Enables oasdiff-grade severity, docs-vs-spec drift, spec badge on endpoint notes |
| `feed` | M6 | RSS/Atom URL | `announcement` documents | APS blog RSS, GitHub `releases.atom`; powers "announced vs silent" correlation |
| `packages` | M6 | package list | `package_release` documents | NuGet/npm/Maven via deps.dev; SDK tracking v2 replaces `sdk/tracker.py` |
| `html_site` | M9 | `sitemap.xml` or same-prefix crawl; robots.txt | readability/Trafilatura main content → `guide` | Generic docs sites; strict host allowlist, page/depth caps |
| `git_markdown` | M9 | git tree | front matter + Markdown → `guide` | SDK READMEs, sample repos |

"Add from URL" becomes adapter-neutral. The resolver asks each adapter's `claims(url)`, shows the preview, and offers *Add to sources* or *Sync once*.

## 7. Outputs: the `Sink` contract

```python
class Sink(Protocol):
    kind: ClassVar[str]
    caps: SinkCaps            # editable (protected regions) | derived (regenerated) ; wikilinks ; assets ; deletes
    def plan(self, desired: Iterable[RenderedNote], scope: RunScope, manifest: Manifest) -> SinkPlan
    def apply(self, plan: SinkPlan) -> SinkResult    # atomic per file; updates this sink's manifest
```

- **Two classes of sink.**
  - The **editable** sink (`obsidian_vault`, or `markdown_tree` in editable mode) has protected regions, user files, conflicts and archive. This is the current `VaultWriter`, which becomes this sink.
  - **Derived** sinks are regenerated from the store and never edited by users, so they need no conflict handling. This keeps the hard problem (merging with user edits) in one place.
- **Rendering split.** `Document → NoteModel` (frontmatter dict + blocks + typed links) → a **dialect renderer** per sink:
  - Obsidian Markdown: wikilinks, callouts, Bases dashboards.
  - GFM with relative links: static sites and Foam.
  - JSON.
  - `llms.txt`.
  - OpenAPI 3.1.

  Link rewriting is a dialect concern, which fixes broken `/en/docs/…` links in Obsidian (VAULT findings) while keeping absolute URLs in JSON.
- **Per-sink manifest and scope.** Each sink has its own manifest table (`sink_manifest(sink_id, path, doc_id, owner, generated_sha, written_at)`). A scoped run plans only inside its scope (VAULT-2). Archiving requires full discovery of that source **and** a whole-source scope.
- **No staging directory.** Plan from desired notes plus manifest plus disk, then apply atomically per file (temp file + `os.replace`, LF line endings, VAULT-4). `run --plan` returns the real `SinkPlan`.

| Sink | Kind | Phase | Output |
|---|---|---|---|
| `obsidian_vault` | editable | M2–M3 | Notes, per-API index notes, `_Changes/` digests (unique names, VAULT-8), `.base` dashboards (no Dataview dependency), consistent property types, Obsidian-safe tags |
| `llms` | derived | M7 | `llms.txt` (global and per API), `llms-full.txt` per API, `llms-changes.txt`; served at `/llms.txt` |
| `skill` | derived | M7 | `SKILL.md` bundle routing agents to local files or the MCP server |
| `jsonl` | derived | M9 | One record per document version and per change; for pipelines and external RAG |
| `markdown_tree` | derived or editable | M9 | GFM tree with Quartz/Starlight-compatible front matter for publishing |
| `openapi` | derived | M9 | Docs-derived OpenAPI 3.1 per API, marked `x-tas-derived: true` |

**Obsidian specifics (contract additions, see findings/vault.md):**

- One type per property key across the vault, with a test.
- Tags from a safe slug function (`aps/dx-sdk-beta-v7-2-0`).
- `aliases` for duplicate basenames.
- Per-API index notes with unique names.
- LF line endings.
- A path-length policy: warn at 200 characters relative to the vault, shorten deep breadcrumb folders deterministically, and keep a full breadcrumb in frontmatter.

## 8. Relationships layer (graph reframed)

Relationships are extracted in core at parse time, not only in the optional graph plugin:

```
relations(src_doc_id, rel, dst_kind, dst_key, dst_doc_id NULL, evidence, run_id)
rel ∈ { REQUIRES_SCOPE, OPERATES_ON (resource), RETURNS_FIELD, ACCEPTS_FIELD,
        LINKS_TO, DOCUMENTED_IN (guide), WRAPPED_BY (sdk member), PROVIDES_ID_FOR / NEEDS_ID_FROM,
        ANNOUNCED_IN, CHANGED_IN }
```

- **Into the vault:** a generated "Relationships" section and properties (`scopes`, `resource`, `related`) using wikilinks. Obsidian's own graph view, backlinks and Bases then work with no plugin (GRAPH-6).
- **Into services:** typed queries such as "endpoints requiring scope X", "what wraps endpoint Y", "impact of change Z", "where does this ID come from". REST, MCP (`find_by_scope`, `get_endpoint`), digests and the Explore UI all use them.
- **Graph plugin:** visualisation (Cytoscape), exports, and an optional **Neo4j Community** mirror for power users. It is built from `relations`, so it needs no separate projection logic, and it carries real typed properties (GRAPH-13). It is removed from the default install path.

## 9. Invariants (each becomes a named test)

| ID | Invariant |
|---|---|
| INV-1 | Same inputs ⇒ byte-identical generated region (200, 304, failure, reparse, render) |
| INV-2 | A scoped run never writes, moves or archives outside its scope |
| INV-3 | Archive only when the source's discovery is complete **and** the run scope is the whole source |
| INV-4 | User-owned content (files, user regions, unknown frontmatter keys) is never lost; any ambiguity produces a conflict copy |
| INV-5 | A stored `cdn_source` is never fetched without re-resolving it from the current TOC |
| INV-6 | CDN build-slug changes produce zero content changes |
| INV-7 | A failure in one source does not change the outcome or output of another |
| INV-8 | Every write path (sync, API, watcher) updates manifest and index in the same transaction boundary |
| INV-9 | No network fetch outside the adapter's fetch policy |
| INV-10 | Every API response matches its OpenAPI schema (schemathesis) |

## 10. Plugins, extras and packaging boundaries

| Entry-point group | Built-ins | Extra |
|---|---|---|
| `tas_sync.sources` | `aps_toc`, `openapi`, `feed`, `packages`, `html_site`, `git_markdown` | `[openapi]`, `[crawl]` |
| `tas_sync.sinks` | `obsidian_vault`, `llms`, `skill`, `jsonl`, `markdown_tree`, `openapi` | none |
| `tas_sync.notifiers` | `inapp`, `webhook`, `apprise` | `[notify]` |
| `tas_sync.llm` | `openai_compatible`, `anthropic` (httpx only) | none |
| `tas_sync.features` | `graph` (Explore UI, exports, Neo4j) | `[graph]`, `[neo4j]` |
| search | FTS5 core; embeddings optional | `[search]` |

- **Core dependencies** shrink to what sync, vault, diff, API and UI need. `neo4j`, `rdflib`, `networkx`, `numpy` and `deepdiff` leave core (OPS-15, GRAPH-10). Plugins are imported lazily, and the app starts with any extra missing.
- **Feature discovery:** `/api/v1/system/features` lists installed and enabled plugins. The UI hides features that aren't installed instead of showing "offline" banners (GRAPH-7).

## 11. Storage and workspace

- **Workspace layout** (`tas-sync init`; default from `platformdirs`; override with `TAS_HOME` or `--workspace`):

  ```
  <workspace>/
    config/settings.yaml, sources.yaml     # user config (no repo defaults committed with personal paths)
    data/state.db, raw/, reports/, backups/, logs/
    vault/  (or any folder the user picks; Obsidian vault)
  ```

  Package defaults (templates, default sources, migrations) ship as package data via `importlib.resources` (OPS-5, PLAT-11).
- **Repositories:** one module per aggregate (`pages`, `versions`, `changes`, `runs`, `jobs`, `manifests`, `relations`, `index`, `settings`) over a shared connection pool with WAL and `synchronous=NORMAL` (PLAT-14). Migrations are transactional, run once at startup, and take an automatic backup first (PLAT-13).
- **Retention and compaction:**
  - Keep raw HTML for every version hash; prune other raw after N days.
  - Drop `snapshots` after migration.
  - Job logs: 14 days.
  - Weekly `VACUUM`/`ANALYZE` job with a size report in Settings → Maintenance.
- **Team-ready seam (D-1):** repositories depend on a small `Database` interface. Every SQL statement stays portable (no SQLite-only syntax outside FTS and search modules, which sit behind a `SearchIndex` interface). A Postgres implementation is a later, separate milestone; nothing in M0–M9 depends on it.

## 12. Jobs, scheduling and locking

- **DB-backed queue** (PLAT-15):
  - Jobs are FIFO with priorities. Each job declares resource locks (`vault:<sink>`, `source:<id>`, `graph`), so a graph rebuild can run while a sync of another source is idle-waiting, and duplicate submissions collapse.
  - `409` is returned only for exact duplicates.
- **Lease lock** (PLAT-6): `locks(resource, holder, host, pid, expires_at)` acquired with one atomic `INSERT … ON CONFLICT … WHERE expires_at < now` and renewed by heartbeat. This works across processes and containers.
- **One scheduler** per workspace (PLAT-5). It is persisted, timezone-aware, records `last_fired_at`, and catches up missed runs with configurable grace. When the queue is busy it enqueues instead of skipping. Schedules carry a scope. For laptops, `tas-sync schedule install` registers an OS task (Windows Task Scheduler, launchd, systemd user timer, cron) that runs `tas-sync run` headless, so syncs happen even when the dashboard is closed.
- **Typed outcomes** (PLAT-8):
  - Run outcome is one of `success | partial | failed | cancelled | interrupted`, with per-source sub-outcomes, and maps 1:1 to the job status.
  - There is one cancel token and one progress writer.
- **Probe jobs** (IDEA-11): cheap, frequent conditional GETs of TOCs and feeds. A structural change (slug-insensitive) enqueues a scoped sync of just that subtree.

## 13. Security architecture (summary; detail in [24 §1](24-production-readiness.md))

- An always-on request guard runs **regardless of auth**: Host allowlist, strict Origin/`Sec-Fetch-Site`, JSON content type on mutations, no side-effecting GETs.
- `AuthProvider` interface:
  - `LocalSession` (default): a one-time launch URL sets an HttpOnly, SameSite=Strict cookie, like Jupyter's token URL. There is no token in query strings and no token handout endpoint for non-loopback clients.
  - `StaticToken`: for headless and CLI clients.
  - `OIDC` (team mode, later).
- Restart-only settings: data, vault and config directories, bind host and Neo4j URI cannot be changed through the API (SEC-2).
- Vault path policy:
  - Canonicalise paths.
  - Allow `.md` only.
  - Deny dot-folders (`.obsidian/`, `.git/`) and Windows ADS or trailing-dot tricks (VAULT-9, VAULT-10).
- Security headers and CSP on all responses (SEC-8).

## 14. Target module layout

```
source/tas_sync/
  core/         settings (one model, field provenance), workspace (platformdirs), logging, errors, clock
  domain/       Document, Operation, Change, Relation, Run/Job enums (shared by API schemas)
  sources/      registry, scope, resolver, adapters/{aps_toc, openapi, feed, packages, html_site, git_markdown}
  fetch/        FetchClient + FetchPolicy (allowlist, redirects, Retry-After, size caps)
  pipeline/     stages + SyncService (per-source isolation), reparse, render, adopt
  diff/         semantic (Operation-level, oasdiff-aligned rules), prose sections, text
  relations/    extractors + queries
  store/        db pool, migrations, repositories/*
  sinks/        registry, obsidian_vault/ (writer, regions, adopt, index), llms, skill, jsonl, markdown_tree, openapi
  services/     pages, changes, search, relations, sources, jobs, schedule, vault  ← used by api/cli/mcp
  api/          FastAPI app, security guard, routers (thin), schemas (response models)
  mcp/          MCP server (stdio + streamable HTTP mount)
  notify/       events, rules, channels (inapp, webhook, apprise), feeds
  ai/           optional LLM providers, prompts, cache, budget (off by default)
  plugins/graph/ visualisation API, exports, neo4j mirror
  cli/          Typer commands (client mode over the API when a server is running)
```

`run.py`, `reparse.py`, `vault/emit.py` (staging/swap) and the `build/lib` copy are removed once their callers move.

## 15. Migration order (strangler, each step shippable)

1. Workspace and settings model (§11) behind the existing paths; no behaviour change.
2. Identity cut-over plus diff from versions (§5.1); retire `snapshots` reads.
3. Reparse on version bump (§5.2), then vault adoption (§5.3) with dry-run, then reindex (§5.4).
4. Extract `SourceAdapter` with `aps_toc` as the only implementation; per-source isolation.
5. Extract `Sink` with `obsidian_vault`; drop staging and swap.
6. Relations table and vault Relationships section; graph plugin reads relations.
7. New adapters and sinks (`feed`, `packages`, `llms`, `skill`, then `openapi`, then generic ones), each behind its own extra and golden tests.
