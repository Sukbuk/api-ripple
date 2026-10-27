# 32: Target architecture: multi-domain, connector-driven core

Status: **proposed** · Builds on [v3/21-target-architecture.md](../v3/21-target-architecture.md) and the Copilot `ARCHITECTURE`, `DATA_MODEL`, `CONNECTORS_AND_SYNC`, `SCHEDULING_AND_CONFIG` and `LOCAL_FIRST_CONTRACT` docs, rebased per [30](30-copilot-review.md) CP-1 to CP-3 and CP-6.
Decisions in scope: D-1, D-2, D-5, D-6, D-8

## 1. Where the code is today (evidence)

| Seam | State at `03a2339` | Gap |
|------|--------------------|-----|
| `adapters/base.py` `SourceAdapter` | Only `kind`, `discover` and `claims_url`. The registry always returns `aps_toc`. | Fetch, parse, identity and policy are hard-wired in `pipeline/page.py:82,154,157` |
| `SourceConfig` (`config.py:41`) | `id`, `title`, `enabled`, `scope`. A single global set of APS base URLs. | No adapter, domain, targets or hosts per source |
| `core/document.py` | Neutral `Document`/`Operation`, **never called** | Every stage uses the APS-shaped `PageDocument` |
| `sinks/base.py` `Sink` | Only `apply_staging(aps_subdirs=…)`; whole-vault staging swap | Not per source; APS terms in the protocol |
| Identity | `page_id` and `page_versions` exist, but there are still 4 `latest_snapshot` read and write paths | v3 M2 cut-over unfinished |
| Fetch policy | SSRF guard opt-in (`fetch/client.py:75`); allowlist hard-coded to Autodesk, GitHub and npm (`fetch/policy.py:46`) | User-added URLs are impossible to allow safely |
| Store | One 2,000-LOC `Store` class; migrations listed in a hard-coded dict | Hard to extend per concern |
| Scheduling | 3 owners (APScheduler, supercronic, OS installer); one global schedule | No per-source schedule |
| Tenancy | No domain, workspace or team column anywhere | — |

## 2. Concepts (D-5)

```text
Workspace (one per install: DB + raw/ + vault/ + exports/ + logs/)
 └─ Domain (organizational boundary: APS, Partner APIs …; vault folder; default policy and schedule)
     └─ Source (the unit of execution, schedule, health, publish and cancel; one connector; immutable id)
         └─ Target (user-facing URL + role, resolved by the connector into artifacts)
Watchlist (saved filter across domains and sources; drives inbox relevance and notifications; never fetches)
```

**Invariants:**

- **ARC-INV-1:** source IDs are immutable slugs, unique across the workspace. The display name is editable.
- **ARC-INV-2:** the connector type is fixed at creation.
- **ARC-INV-3:** a domain's `vault_folder` is set at creation. Changing it is an explicit relocation migration.
- **ARC-INV-4:** archiving disables runs and keeps history. Purging is a separate admin action.

## 3. Connector contract (completes v3 `SourceAdapter`)

Extend the existing `adapters/base.py`; don't create a `connectors/` package (CP-1). A connector owns **how to discover and understand** a provider. Shared services own fetching, storage, diffing and publishing.

```python
class SourceAdapter(Protocol):
    kind: str                        # "aps_toc" | "openapi" | "url_list" | "feed" | …
    version: str                     # recorded on every run and version row
    target_roles: tuple[str, ...]    # e.g. ("toc", "portal_page") | ("spec",) | ("page",)
    capabilities: AdapterCaps        # preview, multi-target, operations, max targets

    def config_schema(self) -> type[BaseModel]: ...          # drives the wizard form
    def validate(self, src: SourceSpec) -> list[Issue]: ...  # no network access
    def fetch_policy(self, src: SourceSpec) -> FetchPolicy: ...  # allowed hosts, budgets: the SSRF boundary
    def resolve(self, ctx, targets) -> list[ResolvedTarget]: ... # portal URL → TOC node (existing resolver)
    def discover(self, ctx, resolved) -> Iterable[Artifact]: ...
    def parse(self, ctx, artifact, body: bytes) -> list[Document]: ...  # one spec → N operations
    def stable_key(self, doc: Document) -> str: ...          # feeds page_id
```

- `ctx.fetch` is the **only** network path. It is restricted to `fetch_policy` hosts, re-validates on every redirect, and has byte, time and rate caps. This closes the opt-in SSRF gap and the `refresh_toc_page` bypass (v3 SEC).
- **`Document` becomes the stored model.** Today's `core/document.py` grows params, request bodies, responses, links and provenance, aligned with the OpenAPI Operation object. APS keeps its extras in `ext["aps"]`. `diff/engine.py` diffs Documents, and APS-specific rules move into an `aps` rule set.
- Adapters register through entry points (`apiripple.adapters`). Only shipped, trusted adapters are loaded in 1.x; there is no plugin marketplace.

| Adapter | Milestone | Notes |
|---------|-----------|-------|
| `aps_toc` | A3 | Today's discovery, fetch, parse and resolver behind the contract. Golden output must stay **byte-identical**. APS SDK tracking becomes an opt-in APS domain hook, not unconditional. |
| `openapi` | A5 | OpenAPI 3.0 and 3.1, JSON and YAML; one Document per operation; key `METHOD path`; local `$ref` only, with depth and cycle caps. Swagger 2.0 is rejected with a message. |
| `url_list` | A5 | Exactly the listed HTTPS pages; title, headings, prose, code and links; warns when the page is JS-rendered or nearly empty. |
| `feed` | A5 | Register the existing unused `adapters/feed_rss.py` (RSS, Atom, GitHub releases): changelog and announcement events. |
| `sitemap`, `git_markdown`, `graphql` | Deferred | Only after pilot demand |

## 4. Data model deltas (reconciled with v3)

**Pre-condition (A0):** finish the v3 identity cut-over. `page_versions` and `documents` become the only read path, and `snapshots` writes stop (`pipeline/page.py:98,130,184`, `reparse.py:136`, `ontology/project.py:484`).

New migration `007_registry.sql`:

```sql
CREATE TABLE domains (
  id TEXT PRIMARY KEY,              -- immutable slug, e.g. 'aps'
  display_name TEXT NOT NULL,
  description TEXT NOT NULL DEFAULT '',
  tags_json TEXT NOT NULL DEFAULT '[]',
  vault_folder TEXT NOT NULL UNIQUE,-- 'APS' for the imported domain
  defaults_json TEXT NOT NULL DEFAULT '{}',   -- policy defaults
  schedule_json TEXT,               -- NULL = inherit global
  enabled INTEGER NOT NULL DEFAULT 1,
  archived_at TEXT, revision INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL);

CREATE TABLE sources (
  id TEXT PRIMARY KEY,              -- immutable, unique across the workspace ('acc_v1')
  domain_id TEXT NOT NULL REFERENCES domains(id),
  display_name TEXT NOT NULL,
  adapter TEXT NOT NULL,            -- fixed at creation
  adapter_config_json TEXT NOT NULL DEFAULT '{}',
  policy_json TEXT NOT NULL DEFAULT '{}',     -- property-level overrides
  schedule_json TEXT,               -- NULL = inherit domain; {"mode":"disabled"} = off
  vault_subfolder TEXT NOT NULL,    -- 'Autodesk Construction Cloud APIs'
  enabled INTEGER NOT NULL DEFAULT 1,
  archived_at TEXT, revision INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
  UNIQUE(domain_id, vault_subfolder));

CREATE TABLE source_targets (
  id INTEGER PRIMARY KEY,
  source_id TEXT NOT NULL REFERENCES sources(id),
  role TEXT NOT NULL, url TEXT NOT NULL, url_canonical TEXT NOT NULL,
  label TEXT NOT NULL DEFAULT '', enabled INTEGER NOT NULL DEFAULT 1,
  position INTEGER NOT NULL DEFAULT 0, options_json TEXT NOT NULL DEFAULT '{}',
  last_check_json TEXT,             -- status, ETag present, doc count, error code
  UNIQUE(source_id, role, url_canonical));

CREATE TABLE source_state (         -- health and missing-document confirmation
  source_id TEXT PRIMARY KEY REFERENCES sources(id),
  last_run_id INTEGER, last_success_at TEXT, last_publish_at TEXT,
  consecutive_healthy_discoveries INTEGER NOT NULL DEFAULT 0);

ALTER TABLE runs ADD COLUMN source_id TEXT;        -- NULL = legacy global run (never back-assigned)
ALTER TABLE runs ADD COLUMN trigger TEXT;           -- manual | scheduled | domain_batch | probe
ALTER TABLE runs ADD COLUMN config_json TEXT;       -- redacted effective config (LF-10)
ALTER TABLE runs ADD COLUMN adapter_version TEXT;
ALTER TABLE page_registry ADD COLUMN missing_since_run INTEGER;
```

- **Scope by join, not by duplicated columns.** `page_id` already starts with `source_id`. `page_registry.source_id` (indexed), joined to `sources.domain_id`, scopes pages, versions and changes. Graph `entities` and `edges` are derived; they gain a `source_id` column at projection time.
- **Change columns** are defined in [33](33-change-intelligence.md) §4.
- **Bootstrap:** `config/sources.yaml` imports idempotently into domain `aps` (`vault_folder='APS'`), with **no change to any `page_id` or note path**. After import, YAML is export and import only (D-6).
- **Store split (ARC-1):** carve `RegistryRepo`, `ChangeRepo` and `JobRepo` out of `Store` as the registry lands. Don't do a big-bang rewrite. Replace the hard-coded `MIGRATION_FILES` dict with a directory scan plus checksums.

## 5. Per-source run and publish

```text
queued → resolving → discovering → fetching → parsing → diffing → planning → publishing → completed
                                                                            ↘ failed | cancelled | partial
```

1. **Lock per source.** `sync_lock.py` takes a key of `source:<id>`. A second request returns `409 SOURCE_BUSY {active_run_id}`. A global cap (default 2) limits concurrent source runs, and the fetcher applies per-host rate limits.
2. **Config snapshot.** The redacted effective config is written to `runs.config_json` **before** any fetch.
3. **No shared staging.** This finishes v3 "no staging". The sink plans against its manifest, scoped to `vault/<domain.vault_folder>/<source.vault_subfolder>/`. It applies with per-file atomic writes and a per-source backup of touched files. Other sources' paths are rejected at plan time (path-safety check).
4. **Quality gate per source.**
   - Discovery must be complete.
   - The fetch success ratio must meet the threshold (default 0.95).
   - Zero documents is a failure unless the adapter declares that empty is allowed.
   - A failed gate means **no publish**, and the previous notes stay byte-identical.
5. **Missing documents (ARC-INV-5).** Set `missing_since_run` only on a healthy, complete discovery. Archive to `_Archive/` only after `consecutive_healthy_discoveries ≥ 2` since then. A 304 or a fetch failure is never evidence of removal.
6. **Derived outputs run after publish and are retryable:** graph projection per source, digests, `llms.txt`, FTS reindex. A failure there marks `derived_pending`; it never rolls back notes.
7. **Domain "Sync all"** enqueues one run per eligible source and returns `{queued:[…], skipped:[{source_id, reason}]}`. There is no mixed-source success ratio.

## 6. Scheduling and policy (D-8)

```text
effective(key) = source.policy[key] ?? domain.defaults[key] ?? global[key]      # each value reports its origin
effective_schedule = source.schedule ?? domain.schedule ?? global.schedule (default: disabled on a fresh install)
eligible = domain.enabled ∧ source.enabled ∧ ¬archived
```

- Schedule JSON is one of three shapes:
  - `{mode: disabled}`
  - `{mode: interval, minutes ≥ 15}`
  - `{mode: cron, expr: 5-field, tz: IANA}`
  
  Every schedule also takes `jitter_s` and `misfire_grace_s`. The API previews the next 3 fire times, with the UTC offset.
- **One owner:** APScheduler inside `apiripple serve`, with an in-memory job store **rebuilt from SQLite on start**. This drops the SQLAlchemy job store (`scheduler.py:132`). Job ID is `source:<id>`, and only the affected job changes when config is edited.
- **Docker:** remove supercronic and `docker/crontab`. The container runs `apiripple serve` with the scheduler on.
- **`schedule_install.py` gets a new job:** keep `apiripple serve --headless` running at login or boot (Task Scheduler, launchd or systemd user unit). It no longer runs `tas-sync run` on its own cron.
- The hard safety ceilings live in the process config and can't be raised from the UI: `max_concurrency ≤ 32`, `rps ≤ 20`, `max_documents ≤ 100k`.

## 7. API (`/api/v1`, real)

v3 M1 promised a typed contract, but `api_v1.py` is a path-rewrite mirror and only one router declares a `response_model`. v4 makes the new resources real routers with Pydantic response models and generates the TypeScript client with `openapi-typescript`, so the hand-maintained `models.ts` goes away.

| Resource | Routes |
|----------|--------|
| Domains | `GET/POST /domains`, `GET/PATCH /domains/{id}`, `POST /domains/{id}/archive` and `/restore`, `POST /domains/{id}/runs` |
| Sources | `GET/POST /domains/{id}/sources`, `GET/PATCH /sources/{id}`, `POST /sources/{id}/archive`, `POST /sources/{id}/validate`, `POST /sources/{id}/preview` (bounded, no persistence), `POST /sources/{id}/runs` |
| Targets | `GET/POST /sources/{id}/targets`, `PATCH/DELETE /sources/{id}/targets/{tid}`, `POST /sources/{id}/targets/reorder` |
| Schedule and policy | Part of the domain or source PATCH body; `POST /schedules/preview` |
| Adapters | `GET /adapters` (capabilities and config JSON Schema for forms) |
| Scoped reads | `GET /changes`, `/documents`, `/search`, `/graph`, `/runs` accept `domain_id` and `source_id`; global scope must be explicit (`scope=all`) |
| Overview | `GET /overview`, `GET /domains/{id}/overview`, `GET /sources/{id}/overview` (KPI strip payloads) |
| Config | `GET /config/export`, `POST /config/import?dry_run=true` |

- **Errors:** `{error:{code, message, details}}`, with these codes:

  | Code | Status |
  |------|--------|
  | `VALIDATION_ERROR` | 422 |
  | `UNSAFE_URL` | 422 |
  | `HOST_NOT_ALLOWED` | 422 |
  | `SOURCE_BUSY` | 409 |
  | `STALE_REVISION` | 409 |
  | `NOT_FOUND` | 404 |

- Unversioned `/api/*` stays as an alias through 1.x, scoped to all domains for reads. Legacy `POST /api/runs` maps to "sync all eligible sources".

## 8. Local-first and security (adopts Copilot LF-01 to LF-12 as tests)

All twelve become automated tests in `tests/test_local_first.py`. The items that need code changes:

| ID | Requirement | Change needed |
|----|-------------|---------------|
| LF-04, LF-08, LF-11 | Passive browsing makes zero outbound requests | Socket-blocking fixture around UI read journeys |
| LF-05 | Loopback default and auth on every bind | Close the v3 findings: `GET /api/system/session` hands out the token, and auth is disabled on loopback (`security.py:27-37`). Move to a same-origin session cookie; header token only for CLI or remote use. |
| LF-09 | No CDN | Ship the fonts (weave W8); audit the mermaid and highlight.js imports |
| LF-07 | Backup and restore | `backup.py` exists; extend it to a consistent snapshot of DB, raw and vault manifest |
| **Per-source allowlist** | User-entered URLs | A target's host is added to the source's `allowed_hosts` only by explicit confirmation in the wizard. Never from an import file. RFC 1918, loopback and link-local addresses are always denied unless the process config allows them. |

## 9. Migration (one-time, rehearsed)

Replaces the Copilot "5 feature flags" approach (CP-6). Steps:

1. Run `apiripple migrate v4 --dry-run`. It prints counts: domains and sources to create, pages matched or unmatched, path collisions, legacy runs left global.
2. Take an automatic backup (DB, raw, vault manifest).
3. Apply in one transaction.
4. Run the verify step (INV checks, `page_id` hashes unchanged, no path changes).
5. Rehearse on a copy of the real data and put the before and after numbers in the PR (lesson 2026-10-22).

Any unmatched page or changed `page_id` **blocks** the migration.
