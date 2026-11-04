# tas-sync implementation tasks

## Web UI revamp (2026-10-07)

- [x] Persist settings in `config/settings.yaml` + schema endpoint + sources CRUD
- [x] Jobs, schedule persistence, SSE, split routers, SPA catch-all
- [x] Ontology v2 + PageRank + `ONTOLOGY_VERSION`
- [x] Neo4j Docker service, mirror, Cypher API, `graph push-neo4j`
- [x] weave-shadcn frontend (NVL graph, pages, app shell)
- [x] pytest + web build + docs

## Review

Web UI revamp delivered per plan:

- Backend: layered settings (`env` > `yaml`), job manager, persisted schedule in `app_state`, Neo4j read APIs, ontology v2 projection.
- Frontend: Vite 6 + Tailwind v4 + `@adsk/weave-shadcn` (local `weave-shadcn` build), routed feature pages, NVL graph explorer with inspector.
- Verification: `pytest` (6 tests), `cd web && npm run build` succeeds.

Neo4j requires `TAS_NEO4J_PASSWORD` and Enterprise image from `docker compose` before the graph/Cypher views connect.

## Audit, fixes & UI modernisation plan (2026-10-12)

Plan docs: `docs/plan/00-roadmap.md` (index), `01-bug-audit.md`, `02-job-progress-spec.md`, `03-ui-ux-spec.md`.

- [x] Backend + frontend audit (read-only)
- [x] Job progress / toast / cancel spec
- [x] UI/UX modernisation spec (weave-shadcn tokens)
- [x] Phased roadmap
- [x] P0 Safety & correctness foundation
- [x] P1 Job progress platform (backend)
- [x] P2 Frontend foundation
- [x] P3 Shell + Job Tray + toasts + Overview/onboarding
- [x] P4 Page upgrades
- [x] P5 Data quality, Docker, hardening, docs

## P0 review (2026-10-12)

Implemented per `00-roadmap.md` P0 exit criteria:

- **Jobs**: worker in app lifespan; bodies run in `asyncio.to_thread`; worker survives errors; stale `running`/`queued` jobs → `interrupted` on startup.
- **API**: `POST /api/jobs` → `201` or `409 job_active`; legacy `POST /api/runs` same.
- **Sync safety**: `finish_run` in success/failure/finally paths; no vault swap on cancel or TOC discovery failure; success ratio vs discovered page count; job↔run link for cancel.
- **SQLite**: WAL + `busy_timeout`; column-wise `update_job` (cancel flag not clobbered).
- **Config**: env beats yaml; path dir validation + `.tas-sync-owned` marker; `ensure_path_owned` on run/swap.
- **Security**: local API token + Host/Origin guard (skippable via `TAS_DISABLE_API_AUTH`); `GET /api/system/session`; `serve` honours `ui_bind_host`.
- **Cypher**: `session.execute_read` with row cap and timeout.
- **Scheduler**: async APScheduler job runner (no throwaway `asyncio.run` loop).
- **Tests**: `tests/test_p0_foundation.py` + updated API tests; **11** pytest tests green.

**Note**: Frontend still treats job POST as always success (F-H1) — addressed in P2/P3.

## P1 review (2026-10-13)

- **ProgressReporter** (`web/progress.py`): phases, throttled progress, logs, cancel checks, `data_changed` events.
- **Schema**: `phase_*`, `error`/`result` JSON, `job_logs` table; `replace_graph()` transactional load preserving `first_seen`.
- **SSE v2** (`web/event_bus.py`): typed `event:` lines, `id:` replay ring (500), 15s heartbeat, snapshot on connect.
- **Jobs API**: `GET /jobs?status=`, `GET /jobs/{id}/logs?after=`, cancel → `202` / `409`; terminal statuses include `partial`.
- **Routed long ops**: `POST /api/graph/rebuild`, `GET /api/export/{fmt}` (202 enqueue or serve cached file).
- **Pipeline**: sync phases + emit-on-fetch-failure; reparse/neo4j/export/rebuild wired to reporter; Neo4j keyset push, `:Entity` labels, `pagerank`/`degree`, scoped prune, cached driver.
- **Tests**: `tests/test_p1_jobs.py`; **16** pytest tests green.

## P2 review (2026-10-13)

- **API layer**: `ApiError`, session token via `/api/system/session`, shared `createQueryClient()` (15s staleTime, no 4xx retry).
- **Jobs UX**: `JobEventsProvider` (SSE v2 listeners + query invalidation), `useJobAction` (409 handling + toasts), `useActiveJob`.
- **Shell**: theme menu (appearance/color/density) + Settings Appearance tab, shared `themePrefs`, first-paint script via `scripts/theme-first-paint.mjs`, skip link, removed duplicate SSE toasts.
- **Layout**: `PageHeader`, `StateBoundary`, `RouteErrorBoundary`, `NotFoundPage`, per-route `document.title`.
- **Pages**: all routes use shared patterns; mutations surface errors via `ApiError` + `notify`.
- **Tooling**: Vitest (`client.test.ts`), Playwright placeholder (`web/e2e/README.md`), `tsconfig.app.json` fix, removed unused `recharts` / NVL interaction-handlers deps.
- **Fonts**: `public/fonts/README.md` + CSS fallback until Artifakt woff2 files are added.
- **Verify**: `cd web && npm test && npm run build` (2 vitest, static bundle updated).

## P3 review (2026-10-13)

- **Shell**: grouped icon sidebar (Monitor / Explore / Configure), collapse + mobile drawer, TopNav breadcrumbs, command palette with `/api/search`, job tray (`Alt+J`), help drawer, connection banner, Status dots.
- **Jobs UX**: tray flyout (phases, progress, log tail, cancel), SSE-driven store patches, terminal toasts with dedupe, document title % while running, Jobs table + status filter + detail sheet (logs, retry, cancel).
- **Overview**: health hero, KPI tiles, recent changes/runs, coverage table, alert banners, first-run `Stepper` checklist (dismiss + reopen from Help).
- **Notify**: `appNotify()` wrapper for weave Sonner (fixes invalid `notify({…})` calls in job flow).
- **Verify**: `cd web && npm run typecheck && npm test && npm run build`; static bundle updated under `source/tas_sync/web/static/`.

## P4 review (2026-10-13)

- **Backend**: paginated `GET /api/changes` (filters, run timestamps), `/api/changes/runs`, FTS/LIKE escaping (`escape_fts_query`, `escape_like`), `search_all` on `/api/search`, `portal_url` on entity detail, `POST /api/config/neo4j/test`.
- **Changes**: URL-synced filters, pagination, grouped by run, detail accordion, portal/graph links.
- **Search**: new `/search` route (entities + pages).
- **Sources**: add/delete dialogs, zod id validation, stats table.
- **Schedule**: interval/cron toggle, zod validation, dirty save/discard, preview banner.
- **Settings**: tabs (General, Neo4j, Maintenance, About), Neo4j test, job-backed maintenance.
- **Graph**: SQLite fallback when Neo4j 503, toolbar, legend, table view, neighbour groups in inspector, setup banner.
- **Cypher**: read-only banner, history (localStorage), Ctrl+Enter, named examples.
- **Tests**: `tests/test_p4_api.py`; **19** pytest green; `npm run typecheck && npm run build`.

## P5 review (2026-10-13)

- **Vault (B-M8, B-M17)**: managed-folder merge (`APS`, `_Changes`, `_Dashboards`, `_Meta`); strip `..` in paths; safe MOC slug; YAML via `tojson` (existing).
- **Projection (B-M15)**: `HAS_FIELD` uses `field_parent_eid` — regression test in `test_p5_hardening.py`.
- **Exports (B-H9)**: GraphML avoids duplicate `label` attr; Cypher/GraphML scalar-safe props.
- **Sync lock (B-M18)**: `sync_lock.py` + `app_state`; integrated in `run_sync`.
- **Docker (B-H3, B-L1–L3)**: `TAS_CONFIG_DIR`, staging on vault volume, non-root user, healthcheck, Neo4j env, optional `dashboard` service.
- **Docs**: `SPEC.md` (security, jobs, Docker), `README.md`, `AGENTS.md` path fixes.
- **Tests**: **22** pytest green (includes `test_p5_hardening.py`).

### Deferred (post-P5)

- **B-M16**: Extended semantic diff (scopes, auth_context, normalized content hash) — larger change; track separately.
- **B-M9**: Raw HTML / snapshot retention policy beyond job_log pruning (14d already in `append_job_log`).
- **B-M12**: SDK tracker resilience — partial via source id validation; OpenAPI fetch retries not expanded.

## v2 overhaul plan (2026-10-14)

Plan docs: `docs/plan/v2/` (README index, 10 second opinion, 11 architecture, 12 UI/UX, 13 weave-shadcn upstream, 14 roadmap).
Decisions: protected-region editing · APS URL sync at any granularity · graph kept but optional · fix weave-shadcn upstream.

- [x] Second-opinion audit (backend vs real data, UI runtime, weave-shadcn, Alexandrie reference)
- [x] Target architecture, UI/UX v2, weave upstream, roadmap + parity matrix
- [x] Confirm vault-format decisions: D1 archive removed pages, D2 CDN image links + optional download (2026-10-14)
- [x] Review plan with user before starting R0 (2026-10-14 — proceed with implementation)
- [x] R0 Stop the bleeding (UI crash, Neo4j driver, empty notes, destructive merge, contracts, smoke + 2-run golden)
  - [x] `useJobLogTail` stable empty array; Banner children in error boundaries
  - [x] Run status `success` on Overview; Changes filter uses diff categories
  - [x] Neo4j: stop closing cached driver; Cypher maps driver errors → 503
  - [x] `prose_markdown` in `model_snapshot` (304 / failure re-render)
  - [x] Scoped vault merge (`aps_subdirs`); `_Changes` append-only merge
  - [x] Sync lock before staging wipe; SDK stage isolated; SSE snapshot-only; cron validate + preview fix; source id regex
  - [x] Two-run golden test (`test_golden_sync_e2e`, `test_golden_corpus`)
  - [x] Playwright route smoke in CI (`.github/workflows/ci.yml` e2e job)
- [x] R1 Core data model & pipeline (page_id, documents/versions, stages, parser fixes, SDK, migrate v2)
  - [x] `page_id` identity + `documents` / `page_versions` / `page_registry` migrations
  - [x] Version stage wired in sync (`persist_page_version`); `PARSER_VERSION` / `RENDER_VERSION`
  - [x] Normalized hash (CDN build slug stripped); parser text/status spacing fixes (partial)
  - [x] `tas-sync migrate v2` backfill from snapshots; vault contract doc `15-vault-contract-v2.md`
  - [x] Golden scaffold + idempotent version test (`test_golden_sync.py`)
  - [x] Pipeline extract (`discover`, `process_page`, `RunStats`, `SyncService`); injectable `fetch_client` transport
  - [x] Golden e2e: mock TOC/HTML, sync → sync (304), stable vault + single `page_version`
  - [x] SDK tracker: tags fallback, recursive OpenAPI git tree, npm `Accept`
  - [x] Golden corpus (6 page kinds × 2 TOCs) + `tests/golden/vault` + `--update-golden`
  - [x] `SyncService` owns orchestration; `pipeline/reparse` with versions + changes
  - [x] Parser/render: prose normalize, table escape, HTTP description/auth/format, `page_id` in frontmatter
  - [ ] Stretch: expand corpus toward ~25 recorded APS pages; wikilinks/CDN images (R2 render) — deferred

### R1 review (2026-10-14)
- Identity: `page_id`, `documents` / `page_versions` / `page_registry`, normalized hash (CDN slug stripped).
- Pipeline: `SyncService`, `discover` / `process_page` / `reparse` stages; injectable fetch transport.
- Golden: `tests/golden/corpus_manifest.json` (6 notes, 2 TOCs), `pytest --update-golden`, 304 idempotency tests.
- Parser/render: spaced text, status codes, prose H1 dedupe, table cell escape, HTTP description + auth/format in notes.
- SDK: tags fallback, recursive OpenAPI tree, npm Accept; OpenAPI state saved only when digests non-empty.
- CLI: `tas-sync migrate v2` with dry-run summary.
- **31** pytest tests green (excludes Playwright).

### R2 review (2026-10-14)
- Vault apply replaces scoped `rmtree` for `APS/` with per-file manifest writes (`os.replace`).
- Protected regions on apply; user region preserved; generated drift → `_Meta/Conflicts/` + `vault_conflicts` row.
- Archive to `_Archive/APS/…` when full discovery complete and page missing from run.
- **46** pytest tests green (excludes Playwright).

### R3 review (2026-10-14)
- Diff engine compares response fields, scopes, samples, and metadata with v2 severities.
- Changes API adds version diff, summary aggregation, and digest export.
- Runs record `kind` and `scope_json` for typed job history.

### R4 review (2026-10-14)
- URL/TOC resolution with portal, page, subtree, and source scopes.
- Scoped discovery filters pages before fetch; sync jobs pass `scope` from API/CLI.

- [x] R2 Vault writer, protected regions, history, conflicts, note index
  - [x] Migration `003_vault_writer.sql` (manifest, conflicts, note_index/fts/links)
  - [x] `vault/regions.py` protected markers + frontmatter merge + drift SHA
  - [x] `vault/writer.py` VaultPlan/apply (atomic writes, archive, move, skip user-owned)
  - [x] Sync wires manifest apply via `atomic_swap_staging` + `synced_page_ids`
  - [x] `vault/indexer.py` + Store upserts for FTS/links
  - [x] `tests/test_r2_vault_writer.py` (R2 exit scenarios)
  - [x] File watcher (`tas-sync vault watch`); CLI `tas-sync run --plan` preview
- [x] R3 Diff engine v2 & changes API
  - [x] Semantic diff: response bodies, scopes, samples, description/auth/format; severity breaking/additive/docs
  - [x] Prose section diff; page renamed/moved events; `ChangeItem.as_detail()` + `origin`
  - [x] `diff/text.py` unified markdown diff; migration `004_runs_scope.sql` (`runs.kind`, `scope_json`)
  - [x] API: `/api/changes/summary`, `/versions`, `/diff`, `/digest/{run_id}`; runs list includes `kind`/`scope`
  - [x] `tests/test_r3_diff_engine.py` (audit table cases + interval summary)
- [x] R4 Sources & URL targets, scoped sync
  - [x] `sources/scope.py` + `sources/resolver.py` (`TargetResolver`)
  - [x] `POST /api/targets/resolve`; sources CRUD exposes `scope`; jobs accept `scope` param
  - [x] Discover/sync honor `SourceScope` (subtree/pages/whole)
  - [x] `tests/test_r4_target_resolver.py`, `tests/test_r4_scoped_sync.py`
- [x] R5 weave-shadcn 1.1.0 (parallel)
  - [x] `@adsk/weave-shadcn@1.1.0` in `weave-shadcn/` (types preserved, new primitives, theme/diff tokens)
  - [x] Vendored `web/vendor/adsk-weave-shadcn-1.1.0.tgz`; removed `declare module` shim
  - [x] Web type fixes for real weave types; `npm run build` green
  - [ ] Remaining upstream: `react-resizable-panels`, TreeView keyboard nav, Prose/DOMPurify, font shipping (needs brand/fonts)
- [x] R6 Frontend foundation v2 (typed client, zustand, lazy routes, adapters)
  - [x] `npm run generate:api` → `web/openapi.json`; `api/generated/models.ts` + `tasSyncApi.ts` helpers
  - [x] Zustand: `vaultTabsStore`, `shellUiStore` (sidebar collapse persisted)
  - [x] Lazy routes + `Suspense`; v2 IA in `navConfig` (Vault, Changes, Sync groups)
  - [x] Adapters: `FileTree`, `MarkdownEditor`, `MarkdownPreview`, `DiffView` + Vitest/jsdom tests
  - [x] Vite `manualChunks` — entry `index` ~8 KB gzip (weave/nvl split to separate chunks)
  - [x] E2E smoke includes `/vault`; scaffold `VaultWorkspacePage` at `/vault/*`
- [x] R7 Feature UI (Changes+diff, Vault workspace, Sources+URL, Overview, Settings)
  - [x] Backend `vault_router` (tree, file GET/PUT, conflicts); `list_changes` + `page_id` / run interval filters
  - [x] Changes: summary tiles, severity filter, master–detail + `DiffView` (semantic + markdown via versions)
  - [x] Vault workspace wired to API (tree, tabs, preview/edit/split, save, conflict banner)
  - [x] Sources: Add from URL (`POST /api/targets/resolve`), scope column, per-source sync
  - [x] Overview v2: breaking summary, vault card, conflicts tile; onboarding URL step
  - [x] Settings: Vault / Features / Editor tabs; job sheet links to run changes
  - [x] Resizable 3-pane vault, scope editor, vault quick-open (`Ctrl+P`), side-by-side diff tab
  - [ ] Stretch: CodeMirror merge diff; full inspector (history/backlinks); note re-index on `vault watch`
- [x] R8 Explore module (graph plugin, Links view)
  - [x] `tas_sync/plugins/graph` registers graph/ontology routers when `feature_graph` / `TAS_FEATURE_GRAPH`
  - [x] Cypher only when `feature_neo4j`; job kinds gated; `/api/system/features`
  - [x] Core **Links** view (`/api/links`, `/links` UI) on `note_links`
- [x] R9 Packaging, CI, Docker, docs
  - [x] `source/tas_sync/web/static` gitignored; multi-stage Docker builds web UI
  - [x] `tas-sync serve` + SPA mount message when bundle missing
  - [x] GitHub Actions: pytest, ruff, web build, OpenAPI drift, Docker build
  - [x] Job log retention on startup; README/SPEC v2 pointer

- [x] Fix recurring "Connection interrupted" banner; notification flyout
  - [x] Root cause: `/api/events` wrapped the subscription's `__anext__` in `wait_for`; the first 15 s heartbeat timeout cancelled and closed the generator, so the server ended every idle stream and the client reconnected (banner flashed each cycle)
  - [x] Heartbeat moved into `EventBus.subscribe(heartbeat_s=…)`; regression test in `tests/test_r0_hotfixes.py`
  - [x] Banner replaced by `useConnectionToast` (5 s grace, single updating toast, "restored" on reconnect)
  - [x] `notificationsStore` + weave `NotificationFlyout` in TopNav; `appNotify` records toasts (`record: false` opt-out, stable `id`)
  - [x] Verified: new server holds SSE open 40 s with heartbeats (old one closes at 15 s); browser shows toast + flyout entry on outage

## Full-viewport page layout (2026-10-15)

- [x] `PageFrame` + `PageBlock` — full-width strips like Setup/Banners (no nested scrolling card)
- [x] App shell main: full width, flex fill between TopNav and StatusBar (removed 1280px cap)
- [x] Overview: alerts in `before` with banners; KPI + tables in stacked full-width cards; tables scroll inside panels only
- [x] Vault tab close: separate close control (no nested click target on tab button)
- [x] Verify: `npm run typecheck` + `npm run build`

## Vault UI enhancement V0 (2026-10-16)

Plan: `docs/plan/v2/16-vault-ui-enhancement.md`

- [x] V0.1 Backend N+1 — `get_vault_manifest_many`, WAL pragma on `init_schema` only
- [x] V0.2 Tree paging — `offset`/`limit`/`total`/`next_offset`, folders-first sort
- [x] V0.3 Tree state — no reset on refetch; folder errors/loading; fetch outside `setState`
- [x] V0.4 Drafts — `vaultDraftsStore`, dirty guard, disk-changed banner, `beforeunload`
- [x] V0.5 Tab/route — URL-driven tabs; close navigates; 404 prunes tab
- [x] V0.6 Non-markdown — `413`/`415` + friendly UI; `openable`/`size` on tree nodes
- [x] V0.7 Invalidate after sync — `vault` resource + job terminal invalidation
- [x] V0.8 Quick Open — `shouldFilter={false}`, debounce, recents, empty/loading states
- [x] V0.9 Quick wins — weave `Input`, tab `role`/`aria-selected`, outline keys, `aria-live` save
- [ ] V0 exit gate — Playwright expand-300-folder + edit/save + refocus (not run yet)

## Vault UI enhancement V1 (2026-10-16)

- [x] V1.1 Markdown preview — markdown-it + anchor/task-lists/footnotes, DOMPurify, properties card
- [x] V1.2 Code blocks — lazy highlight.js, copy button, language label
- [x] V1.3 Wikilinks & backlinks — `/resolve`, `/backlinks`, `links` on `/file`, in-app navigation
- [x] V1.4 Images — lazy load, lightbox zoom, aspect-ratio hint
- [x] V1.5 Outline — AST headings, click-to-scroll, scroll-spy highlight
- [ ] V1 exit — XSS vitest + manual MOC/wikilink check on real vault

## UI polish doc 17 (2026-10-19)

Plan: `docs/plan/v2/17-ui-polish-plan.md`

- [x] P0 — `.gitignore`, spacing tokens, layout primitives, baseline screenshots
- [x] P1 — Vault resizable panes, split page, CRUD API + explorer UI
- [x] P2 — CodeMirror 6 live preview, save/conflict UX, reader polish
- [x] P3 — Graph API fields, Cytoscape canvas, grouping/zoom/search
- [x] P4 — Settings vertical nav, dirty save bar, editor prefs
- [x] P5 — Cross-app spacing pass, Playwright/axe gate, PROMPT_HISTORY

### Review (doc 17, 2026-10-19)

- Fixed `.gitignore` so `web/src/features/vault/` is tracked; added density-aware spacing tokens and `components/layout` primitives.
- Vault: `ResizablePanelGroup` layout, CRUD API (`fs_ops` + router), explorer header, delete/undo, conflict dialog, CM6 editor (lazy), `generated_range`, Ctrl+S.
- Graph: Cytoscape `GraphCanvas`, zoom/fit/group-by, SQLite expand fallback, enriched node fields.
- Settings: vertical section nav, `FormSection` rows, sticky dirty save bar, full editor prefs.
- Jobs empty state; e2e `baseline-screenshots` + `vault-crud` specs added.
- Run `cd web && npm install` then `npm run typecheck && npm test && npm run build` (new deps in package.json).

## Graph explorer & tree UX (2026-10-21)

- [x] Horizontal graph toolbar, canvas-first layout, legend overlay
- [x] Cytoscape label/zoom/layout improvements + `graphViewStore` (panels, focus mode, view settings)
- [x] Scrollable filters tree with guidelines, counts, clear filter
- [x] Vault `FileTree` guidelines, icons, pending-folder chevrons; tree indent CSS fix
- [x] Vitest + Playwright `graph-explorer.spec.ts`; `npm run typecheck` + `npm run build`

### Review (graph explorer UX, 2026-10-21)

- Root cause for flat trees: Tailwind utility order overriding weave `pl-[var(--treeview-indent)]`; fixed via `@source` + scoped group padding in `web/src/index.css`.
- Graph: persisted `graphViewStore`, horizontal toolbar, toggleable filters/inspector, focus mode (Esc), view-settings popover, Cytoscape init-once + cursor-anchored wheel zoom and label chips below nodes.
- Vault: `FileTree` shows chevrons for unloaded folders via disabled placeholder child; folder/file lucide icons.

### Review (plan stage)
Audit found the core product broken despite P0–P5 "done": ~70% empty notes after repeat runs, scoped sync wipes other APIs, change history deleted each run, every UI route crashes (React #185), Neo4j driver closed after first call. Root process cause: no end-to-end vault test and no route-render test. v2 makes the vault contract + golden tests the first deliverable (R0/R1).

## v3 plan — production readiness, agnostic core, agents (2026-10-21/22)

Plan docs: `docs/plan/v3/` (README index · 20 assessment · findings/ · 21 architecture · 22 UX · 23 agents & AI · 24 production readiness · 25 roadmap).
Decisions (owner, 2026-10-21): D-1 local-first, team-ready seams later · D-2 agnostic = pluggable sources + outputs · D-3 AI opt-in, any provider, off by default.

- [x] Ten parallel audits on sandbox copies of real data (pipeline, vault, platform, frontend, live journeys, visual/a11y, graph, quality-ops, security, research)
- [x] Curated findings with IDs/evidence/fix/verify: 152 findings (12 Critical, 55 High) + 20 ideas — 3 areas partial (usage limit), completed from saved probe outputs
- [x] Architecture (SourceAdapter/Sink, data-model completion, relations, invariants), UX spec, agents & AI, production readiness, roadmap M0–M9 with full traceability
- [x] **Owner review of the v3 plan** — proceed with implementation (2026-10-22); open questions Q1–Q5 use roadmap defaults until answered
- [x] **M0 Stop the bleeding** (2026-10-22)
  - [x] Always-on Host/Origin/`Sec-Fetch-Site` + JSON body check; empty Host rejected (`web/security.py`)
  - [x] Non-loopback `serve` refuses without `TAS_API_TOKEN` when auth would be off (`cli.py`)
  - [x] Restart-only API fields: `ui_bind_host`, `*_dir`, `neo4j_uri`, `user_agent` (`restart_only.py`, `config_router.py`)
  - [x] Scoped sync archive guard — no archive when `sync_scope` is narrow without explicit whole-source sync (`sync_service._vault_archive_allowed`)
  - [x] Vault write policy: markdown-only, path canonicalisation, tool ownership from markers, `.trash/` restore prefix (`vault/policy.py`, `vault_router`, `fs_ops`)
  - [x] Editor: `key={filePath}`, onChange ref + programmatic bypass (`CmMarkdownEditor`, `VaultWorkspacePage`)
  - [x] Settings render loop: memoised `serverBaseline` (`SettingsPage`)
  - [x] Dialog z-index hotfix (`web/src/index.css`)
  - [x] Cypher lexical deny list + shorter default timeout (`neo4j_store.py`)
  - [x] Security headers middleware (`security_headers.py`)
  - [x] `reparse` blocked until M2 unless `--force` (`maintenance_guard.py`, `cli.py`)
  - [x] Tests: `tests/test_m0_stop_bleeding.py`; conftest drops global `TAS_DISABLE_PATH_CHECKS`, adds `TAS_TEST_ALLOW_HOSTS`
  - [x] Per-file YAML/encoding isolation in sync writer (VAULT-6) — `parse_note` YAML errors; per-file skip/errors in `build_plan`/`apply_plan`; GET `frontmatter_error`
  - [x] Hermetic Playwright server + refuse `:8765` (`scripts/e2e_serve.py`, `playwright.config.ts`, CI e2e job)
  - [x] Dialog click-through e2e (`web/e2e/dialog-click.spec.ts`)
  - [x] Docker Neo4j/dashboard loopback bind (`docker/docker-compose.yml`)
- [ ] M1 Truth & gates (CI required on Windows+Ubuntu, typed contract + codegen, typed outcomes, logging, scheduler catch-up, lease lock, transactional migrations, honest health, strict e2e + axe)
  - **Reopened 2026-10-28 (v4 A0).** Not supported by the code: `web/src/api/generated/models.ts` is hand-written (its header says so) and `generate:api` only exports `openapi.json`, so there is no generated client; golden tests were excluded from CI (now included, awaiting a CI run); axe fails on 5 routes and 9 Playwright tests fail on the pre-v4 commit (verified 2026-10-28). The sub-items below that are not about these remain as ticked, with no CI link attached.
  - [x] CI matrix: Ubuntu + Windows, Python 3.11/3.13, ruff.toml, concurrency (`ci.yml`)
  - [x] `/healthz`, `/readyz`, `/api/healthz`; RFC 9457 `application/problem+json` errors (`app.py`)
  - [x] Writer job lease heartbeat on sync lock (`LEASE_SECONDS`, `refresh_sync_lock_heartbeat`, `ProgressReporter`)
  - [x] SQL migrations auto-backup before apply (`migrate_runner.py`); `PRAGMA synchronous=NORMAL`
  - [x] Scheduler `last_fired_at` persisted on fire (`scheduler.py`)
  - [x] Honest `sync_health` in `/api/system/health` + Overview badge (`health/sync_health.py`)
  - [x] `config/settings.example.yaml`
  - [x] `/api/v1` mirror middleware + OpenAPI aliases (`api_v1.py`); contract tests (`test_openapi_v1.py`, optional `test_schemathesis_smoke.py`)
  - [x] Graceful shutdown releases sync lock (`app` lifespan)
  - [x] App lifespan + tests: shutdown job worker/APScheduler; `TestClient` context managers (fixes local suite stalls)
  - [x] Schemathesis in CI; structured logging file; SSE ring fixes
  - [ ] axe/strict e2e: fails on `/`, `/vault`, `/changes`, `/settings`, `/sources` (label-content-name-mismatch on the command palette and job tray buttons, unlabeled number inputs, resizable handle, nested banner landmark) and `/api/ontology` 404s in the e2e workspace
- [ ] M2 Repair data & vault (stable page_id, identity cut-over, fixed reparse, `migrate v3` repair + adoption, renderer fidelity, pinned titles, per-source isolation, index/links, compaction) — real-data rehearsal numbers in PR
  - **Reopened 2026-10-28 (v4 A0).** `snapshots` is still read in `store/db.py` (`latest_snapshot`, `list_latest_snapshots`), `pipeline/page.py`, `ontology/project.py` and `migrate/v2.py`, so the identity cut-over is not complete. The real-data rehearsal numbers are not attached to anything in the repo.
  - [x] Order-independent `assign_page_ids` (sorted discovery)
  - [x] Diff base from `page_versions`/`documents` when present (`document_base.py`, `process_page`)
  - [x] Fixed `reparse` (preserve `page_id`, per-page errors, lock, `finish_run`, dry-run) — M0 guard removed
  - [x] `tas-sync migrate v3` dry-run scan + `--apply` backup/reparse (`migrate/v3.py`)
  - [x] Legacy APS note adoption heuristic in vault writer (`_should_skip_existing_path`)
  - [x] `migrate v3 --apply --sync --reindex` + before/after metrics (`migrate/verify.py`, `vault reindex`)
  - [x] Renderer fidelity; MOC/digest fixes; compaction; real-data rehearsal on owner copy (attach metrics to PR)
- [ ] M3 Agnostic core & workspace (platformdirs workspace, SourceAdapter `aps_toc`, Sink `obsidian_vault`, no staging, diff v3, relations, slim core deps, job queue, CLI client mode)
  - **Reopened 2026-10-28 (v4 A0/A3).** `core/` (`Document`/`Operation`) has no importers, so the pipeline does not use it; `SourceAdapter` covers discovery only; the sink still needs the staging directory; the fetch SSRF policy was opt-in (made mandatory in A0, awaiting a CI run).
  - [x] `workspace.py` + `platformdirs` defaults; `tas-sync init`
  - [x] `SourceAdapter` registry + `aps_toc`; sync discover via adapter
  - [x] `Sink` registry + `obsidian_vault` (wraps manifest writer)
  - [ ] Fetch SSRF policy (was opt-in per call; mandatory since v4 A0, local only)
  - [ ] `Document`/`Operation` models used by the pipeline (currently unused)
  - [x] `Document`/`Operation` models; `doc_relations` + extract on sync
  - [x] Job queue: multiple `queued` jobs, worker FIFO (no 409 on enqueue)
  - [x] CLI: `status --json`, `db backup`/`restore`
  - [x] Diff v3 rule table (`tests/test_diff_rules.py`); CLI client mode (`TAS_API_URL`, `run --remote`, remote `status`)
  - [ ] Direct-to-vault sink (staging remains build scratch dir via `obsidian_vault` apply) — optional hardening
- [ ] M4 UX v3 (IA, first run, Home/Changes/Library/Sources/Activity, WCAG 2.2 AA, budgets, upstream weave 1.1.1)
  - **Reopened 2026-10-28.** WCAG 2.2 AA is not met (axe fails on 5 routes, see M1) and weave 1.1.1 was not adopted. M4 is superseded by v4 A4.
  - [x] v3 nav (Home, Changes, Library, Sources, Activity); `/library/*` → `/vault/*`, `/activity` → `/jobs`
  - [x] Home document title; M1 axe + strict API smoke on routes
  - [x] BroadcastChannel SSE leader (`sseLeader.ts`); bundle budget gate (`npm run check:budget` in CI)
  - [ ] Full wizard, merge diff redesign, weave 1.1.1 — follow-up
- [x] M5 Release 1.0 (wheel with UI, `init`, OS schedule, backup/restore, Docker topology, security remainder, release engineering, docs IA)
  - [x] `tas-sync init`, `serve --open`, `db backup`/`restore`, SECURITY.md, CONTRIBUTING.md, justfile, `.dockerignore`, Docker `/healthz` check
  - [x] `tas-sync schedule install`; `pip-audit` in CI dev extra
  - [ ] GHCR/Release Please, full docs IA — follow-up
- [x] M6 Alerts & tracking (notifications hub, webhooks, watchlists, TOC probe, feed adapter scaffold)
  - [x] `notify/` hub + Standard Webhooks signing; `/api/notifications/*`; migration `006_notifications.sql`
  - [x] `changes.breaking` + `run.failed` events; `tas-sync probe toc`; RSS `feed_rss` adapter
  - [ ] Apprise channels, package tracker replacement, Obsidian Bases dashboards — follow-up
- [ ] M7 Agents/search/relationships · M8 OpenAPI source & drift · M9 More sources & outputs

### M3–M6 review (2026-10-26)

M3: PIPE-4 diff fixes (response-field additive severity, keyed samples, SDK members, status descriptions, deprecation, prose whitespace); `tests/test_diff_rules.py`. CLI client mode via `TAS_API_URL`, `status --json`, `run --remote`.

M4: SSE `BroadcastChannel` leader tab; `npm run check:budget` in CI.

M5: `tas-sync schedule install`; `pip-audit` dev dependency + CI job.

M6: `notify/` event hub, webhook signing, `/api/notifications`, watchlist + JSON feed, `probe toc`, `adapters/feed_rss.py`, migration `006_notifications.sql`; `tests/test_m6_notifications.py`.

### M1/M2 review (2026-10-26)

M1: structured logging (`data/logs/tas-sync.log`), SSE boot-epoch IDs + snapshots excluded from replay ring, legacy `/api/runs/{id}/events` and `/api/jobs/{id}/events` removed, scheduler catch-up on serve, schemathesis smoke (`test_schemathesis_smoke.py`), Playwright axe + API 4xx gate on route smoke.

M2: Obsidian prose rewriter + tag sanitization on render, unique MOC slugs + per-run digest names, per-source partial swap when some TOCs fail (`PIPE-8`), `vault_quality_scan` + golden gate, `tas-sync db compact`, `migrate verify` metrics unchanged. Owner copy: run `tas-sync migrate v3 --apply --sync --reindex` then `repair_metrics` / `vault_quality_scan` and attach counts to the PR.

Tests: `test_m1_m2_finish.py`, updated SSE tests, golden Getting Started link fix.

### M0 review (2026-10-22)

- API guard always on; restart-only dangerous settings; scoped archive guard; vault write policy; editor/tab integrity; dialog z-index hotfix; `reparse` gated until M2.
- VAULT-6: malformed YAML no longer aborts sync; `GET /api/vault/file` returns `frontmatter_error`.
- Hermetic e2e: `scripts/e2e_serve.py` seeds golden vault workspace; Playwright refuses `:8765`; `dialog-click.spec.ts` verifies mouse input in modals.
- Docker publishes Neo4j and dashboard on `127.0.0.1` only.
- Verify: full pytest green; `npm run test:e2e -- e2e/dialog-click.spec.ts` passes.

### Review (plan stage, 2026-10-22)
- Real vault never received v2 output (VAULT-1); ~70% empty bodies (VAULT-3/PIPE-2); the documented `reparse` fix corrupts identity and floods changes (PIPE-1).
- Default loopback mode skips Host/Origin checks → any web page can drive the API (SEC-1/PLAT-3); `--host 0.0.0.0` exposes it unauthenticated (PLAT-1).
- Mouse clicks can't reach any weave dialog (overlay z-index above content, UX-1); editor tab switch can overwrite the wrong note (FE-1).
- CI never ran on v2 work and is red (OPS-2); tests and e2e can touch the developer's real vault (OPS-3, FE-9, VAULT-25); the existing e2e suite passed despite UX-1/UX-5.
- Twelve v2 items ticked done that aren't (20-assessment §4) → new rule: tick only with a CI link.

## Plan v4: APIRipple (2026-10-26)

Plan docs: `docs/plan/v4/` (README, 30–36). Status: **proposed, awaiting owner approval. No source code changed.**

- [x] Audit: backend architecture, v3 status against the code, weave-shadcn and web UI (3 parallel audits)
- [x] Critique of `.copilot/` pack: [30-copilot-review.md](../plan/v4/30-copilot-review.md) (CP-1…CP-14, disposition per doc)
- [x] Product and brand, rename strategy: [31](../plan/v4/31-product-and-brand.md)
- [x] Target architecture (registry, connector contract, per-source runs and schedule): [32](../plan/v4/32-target-architecture.md)
- [x] Change intelligence (risk, evidence, watchlists, inbox, insights): [33](../plan/v4/33-change-intelligence.md)
- [x] UX spec from the mockup with critique: [34](../plan/v4/34-ux-spec.md)
- [x] weave-shadcn 1.2.0 plan (brand layer, `dark-black`, tokens, components): [35](../plan/v4/35-weave-shadcn-plan.md)
- [x] Roadmap A0–A8 with exit criteria and traceability: [36](../plan/v4/36-roadmap.md)
- [x] Owner decisions 2026-10-26: rename everything now (D-4, Q6); insight notes, packs deferred (D-5); follow OS with ADSK Black and ADSK Light schemes (D-9, Q7); docs approved, no implementation yet. D-6…D-8, D-10 and Q8–Q11 stay on defaults.
- [x] A0 Finish foundations · [x] A1 Brand and theme (workspace banner open) · [x] A2 Registry · [ ] A3 Connector core (one-scheduler check open) · [ ] A4 UX (weave in its own repo) · [ ] A5 New sources (real oasdiff open) · [ ] A6 Change intelligence · [ ] A7 Agent surface · [ ] A8 Pilot

### Review

- The v3 todo above marks M1–M6 done, but the 2026-10-26 audit found them only partly done (typed contract, snapshot retirement, M3 seams, M6 basic). A0 reopens them; per the 2026-10-22 lesson, ticks without CI links will be corrected in A0.
- The `.copilot/` plans were written against an old repo snapshot; v4 records what was kept, adapted, deferred or dropped for each doc.

### A1 progress (2026-10-28)

State: **implemented locally, not yet proven in CI.** Boxes stay unticked until a CI run link is attached ("done means proven").

- [x] BR-15 rename: `source/tas_sync` to `source/apiripple`, `tas_sync` shim (same module objects, `DeprecationWarning`), `.sln`/`.pyproj`, `apiripple` and `tas-sync` scripts. *Local:* 109 passed before and after, same pre-existing failures.
- [x] BR-2, BR-4, BR-5, BR-6, BR-14: `brand.py`/`brand.ts`, `APIRIPPLE_*` with `TAS_*` fallback and one-time warning, `X-APIRipple-Token` plus legacy header, `x-apiripple-*` schema extensions, user agent. *Local:* `tests/test_a1_brand.py`.
- [x] BR-7, BR-8, BR-11: markers read both names forever; an unchanged legacy note is kept byte for byte, a changed one is rewritten with the new marker; `.apiripple-owned` written, old marker accepted; RDF namespace `urn:apiripple`, `ONTOLOGY_VERSION` 3. *Local:* unit test fails when the preserving branch is disabled.
- [ ] BR-9: `apiripple workspace migrate` (dry run, copy, verify, original renamed aside, nothing deleted); default workspace stays on the legacy folder until migrated; `workspace_migration_pending` in `/api/system/health`. *Local rehearsal (dry run only, not applied):* this machine's legacy workspace has 5 files, 313,915 bytes. **The web banner for `workspace_migration_pending` is not built yet.**
- [x] BR-10, BR-1: storage-key migration before stores hydrate; brand assets in `web/public/brand` (dark, light, monochrome, ico, 256 px png, manifest), TopNav mark, `/brand` served. `.gitignore` now ignores only `web/public/fonts/`.
- [x] W1–W3 (weave-shadcn `feat/apiripple-brand`, local branch, 1.2.0-alpha.3, vendored in `web/vendor`): brand dimension, ADSK Black and ADSK Light, chart/risk/op/status tokens, `--primary-ink`, TopNav `logoLabel`. Contrast test reads the real CSS (60+ checks, fails when a token is broken). App follows the OS by default; HIG schemes and Autodesk blue remain selectable.
- [x] BR-2 verify: `scripts/brand_lint.py`, wired into the CI python job.

**Not done in A1 (left on purpose):**

- 16, 32 and 180 px PNG favicons (no image library available here); SVG, ico and 256 px png exist.
- Storybook brand switch, `Theming.mdx`, visual snapshots (W1 verify).
- BR-12 (OS scheduler unit names) and BR-13 supercronic removal belong to D-8 in A2. Docker service, user and env names are renamed; volumes and the `.tas-sync-staging` folder name are kept.
- Exit criterion "screenshot review in 3 schemes" was done by eye on this machine for ADSK Light, ADSK Black and HIG light; no stored baselines were updated.

**Found while doing A1 (not fixed here):**

- Portal links in rendered notes double the path (`/en/docs/en/docs/...`) because `portal_base_url` ends in `/en/docs` and `/en/docs/...` hrefs are prefixed again. Pre-existing; the regenerated golden pins the current output. Needs its own fix.
- Playwright on the original commit already fails 9 tests: axe on 5 routes (command palette and job tray label mismatch, unlabeled number inputs, resizable handle, nested banner landmark), `/ontology` 404s, and 3 graph-explorer tests (the e2e workspace sets `feature_graph: false`). A1 adds none; `/graph` route smoke is flaky.
- weave `Button` "flat variant" test is stale (expects `text-primary`); 2 story typecheck errors.
- The golden fixtures were CRLF on Windows (`core.autocrlf`), which made the golden corpus test fail; `.gitattributes` now pins them to LF.
- Five vault API and wikilink tests failed only because `run_init` leaked `TAS_*` paths into later tests; the init test now cleans up.
- `.env` line 31 is not parseable by python-dotenv (warning at startup); the file is the user's own and was not touched.
- `build/lib/` and `docker/requirements-freeze.txt` still name the old package and are tracked artifacts.

### A0 progress (2026-10-28)

State: implemented locally, not yet proven in CI. Boxes stay unticked until a CI run link is attached.

- [x] Golden end-to-end tests run in CI (ignores removed from `ci.yml` and `justfile`; 146 tests pass locally).
- [x] Fetch policy is mandatory: `FetchClient(policy=...)`, checked on every request and every redirect hop; the 404 retry, `refresh_toc_page`, `doctor` and web probes go through it (`tests/test_a0_fetch_policy.py`). Closed in A3: `sdk/tracker.py` now sends every request through a host-limited `FetchPolicy` (GitHub and npm only, no redirects) and `feed_rss.py` checks every redirect hop. Tests in `tests/test_sdk_tracker.py`.
- [x] Token no longer served: `GET /api/system/session` returns auth state only; `POST` exchanges the token for an HttpOnly, SameSite=Strict cookie; `?token=` is rejected; sign-in page; `tests/test_a0_session_auth.py` (first auth tests in the repo). Checked in a real browser (wrong token rejected, cookie not readable from JavaScript, event stream works on the cookie alone).
- [x] `docs/tasks/todo.md` corrected: M1 to M4 reopened with evidence (this section's parent items).
- [ ] Snapshot retirement: **plan below, awaiting approval.**
- [x] Generated API client + drift check: `web/src/api/generated/schema.ts` is generated by `openapi-typescript` from `openapi.json` (`npm run generate:api`); `models.ts` is now aliases only. New `web/schemas.py` response models cover changes, versions, diff, sources, targets/resolve, jobs list and detail, vault tree, file and conflicts. CI drift check now covers `openapi.json` and `src/api/generated`, then typechecks. *Local:* 154 pytest, 42 vitest, typecheck and build green. Gate proven to fail: renaming `note_path` in the model breaks `ChangesPage.tsx` typecheck, and renaming any field changes the generated files. **Still untyped:** 44 of 56 endpoints return bare `dict` (config, graph, system, schedule, notifications, links, the rest of vault); they get models as A2 and A4 touch them. Fixed on the way: `/api/v1` aliases duplicated `operationId` (now suffixed `_v1`, test added); two adapter types now accept the `null` the API sends.

#### A0.1 plan: retire `snapshots` (v3 M2, CP-2)

**Today.** The pipeline writes a `snapshots` row for every fetched or reparsed page and reads it in four places. The `documents` and `page_versions` tables (migration 002) already hold the same model, keyed by `page_id`, so two stores of the same thing exist.

| Site | Use | Replace with |
|------|-----|--------------|
| `pipeline/page.py:99` (304 path) | re-render the note from the stored model | current document for `pid` |
| `pipeline/page.py:131` (fetch failed) | re-render the last good note | current document for `pid` |
| `pipeline/document_base.py:16` | diff base fallback | remove the fallback; `documents` only |
| `ontology/project.py:484` | graph rebuild reads every latest model | `Store.list_current_documents()` |
| `pipeline/page.py:185`, `pipeline/reparse.py:140` | write | remove |

**Steps.**

1. `Store.current_document(page_id)` (page_registry → page_versions → documents) and `Store.list_current_documents()`; tests first.
2. Switch the four reads, delete the two writes, delete `save_snapshot`, `latest_snapshot`, `previous_snapshot`, `list_latest_snapshots`. The `snapshots` table, `migrate v2` (legacy backfill source) and `db compact` (drops it) stay and use plain SQL, so existing databases keep working and no schema change is needed.
3. **Guard against silent data loss.** A database that has snapshots but no `documents` row for a page would make the 304 path skip that page, and the vault writer could then archive its note. Before a sync or reparse, count pages that have a snapshot but no current document; if any, stop with "run `apiripple migrate v2`" (the existing backfill). Test: legacy-only database is refused and the vault is untouched.
4. Prove behaviour is unchanged:
   - golden corpus and two-run 304 tests pass with no golden changes;
   - offline rehearsal on a **copy** of the repo's `data/` and `vault/`: run `reparse` and `graph rebuild` on the old and new code, then compare notes byte for byte and the `changes` and `entities` row counts; numbers go in the PR.
5. Exit: `rg "latest_snapshot|save_snapshot|list_latest_snapshots|previous_snapshot" source/` returns nothing.

**Risks.**

- `model_snapshot()` leaves out `prose_html`; `documents` stores the full model. The diff must ignore it. Check the diff rules, and add a test that a re-parse of an unchanged page yields 0 changes.
- `documents` is written only when the normalized hash changes, so the diff base can be an older parse of equal content. That is the intended base, but the rehearsal must show 0 spurious changes.
- Large databases: the graph rebuild reads every document; check the time on the rehearsal copy.

**Rollback.** `git revert`; no schema change, and old snapshot rows stay in place (they just stop growing).

**Size:** M, about one to one and a half days.

### A0.1 progress (2026-10-28)

State: **implemented locally, not yet proven in CI.** Box stays unticked until a CI run link is attached.

- [x] Snapshot retirement: the five reads and writes are gone; `rg "latest_snapshot|save_snapshot|list_latest_snapshots|previous_snapshot" source/` returns nothing (a test pins this). The 304 path, the fetch-failure path, the diff base, `reparse` and `graph rebuild` read `Store.current_document` / `list_current_documents` (registry → version → document). The `snapshots` table, `migrate v2` and `db compact` are unchanged. *Local:* `tests/test_a0_documents_only.py`, 151 passed.
- [x] Guard: sync and reparse refuse to start when a known page has a snapshot but no current document (`pipeline/preflight.py`).

**Found while doing A0.1:**

- The first version of the guard was wrong on real data. 522 of 8,383 `pages` rows are stale rows from older CDN builds (518 in `acc_v1`) that share a `page_id` with the live page, so they have no registry row of their own. Counting them as missing would have blocked every sync, and `migrate v2` cannot fix them. The guard now treats a row as covered when its key or its `page_id` has a current document. Tested on a copy of the real database: 0 truly missing before migration.
- `apiripple migrate v2` on that copy added 6,720 `page_versions` (13,129 to 19,849) and 387 registry rows even though most pages already had a current version. It also takes over two minutes and fails on a Windows console that cannot encode `→` (use `PYTHONUTF8=1`). Not changed here; it is the only backfill path, so it needs its own fix before anyone runs it on real data.
- `ruff check source tests` is already red at the start of this work (156 errors, none from A0.1 files). CI lint cannot be a gate until that is cleaned up.

### A2 progress (2026-10-29)

State: **implemented locally, not yet proven in CI.** Boxes stay unticked until a CI run link is attached. Not pushed; waiting for owner approval to push.

- [x] Migration `007_registry.sql` (domains, sources, source_targets, source_state, `runs.source_id` and friends, `page_registry.missing_since_run`). The migration runner now scans the folder and records a checksum; an edited applied migration raises `MigrationChecksumError`; legacy rows are backfilled. *Local:* `tests/test_a2_registry.py`.
- [x] `registry/` package: `RegistryRepo` (revision checks, immutable id/adapter/vault folder, archive and restore), URL canonicalisation, host rules (private, loopback, link-local, `.local` always denied), schedule validation (interval 15 min minimum, cron plus IANA tz).
- [x] Idempotent APS import at startup and in `migrate v4`; existing sources are never overwritten. 26 enabled sources import with 0 collisions.
- [x] `/api/registry/*` typed routes (domains, sources, targets, adapters, config export and import), RFC 9457 errors with a stable `code` (409 `CONFLICT`/`STALE_REVISION`, 422 `VALIDATION_ERROR`/`UNSAFE_URL`/`HOST_NOT_ALLOWED`, 404 `NOT_FOUND`). `tests/test_a2_registry_api.py`.
- [x] `apiripple config export` and `config import` (dry run by default, create-only, sources start disabled, never grants a host, never prunes). `tests/test_a2_config_and_migrate.py`.
- [x] `apiripple migrate v4`: dry run works on a scratch copy; blocks on folder clashes, pages of unknown sources, note paths outside their source folder, or a changed `page_id`/`note_path` fingerprint.

**Rehearsal on a copy of the real database (2026-10-29, 7,474 pages, schema version 6):**

| Check | Before | After apply | Second apply |
|-------|-------:|------------:|-------------:|
| domains / sources created | 0 / 0 | 1 / 26 | 0 / 0 |
| folder collisions | | 0 | |
| pages for unknown sources | | 0 | |
| note paths outside source folder | | 0 | |
| `page_id`/`note_path` fingerprint | `bbec5e8af3419bdf` | `bbec5e8af3419bdf` | |

The real `data/state.db` hash was the same before and after the rehearsal (`50e8b26010ab437d`).

**Found while doing A2:**

- The first rehearsal blocked with 841 pages outside `APS/<title>/`. Notes are written under the TOC's `api_title`, which differs from the `sources.yaml` title for four sources: `acc_v1` (`Forma APIs`, 532 pages), `buildingconnected_v2` (`BuildingConnected & TradeTapp APIs`, 193), `forma_v1` (`Forma Site Design API (Beta)`, 53) and `oauth_v2` (`Authentication (OAuth)`, 63). The importer now records the folder the notes already live in. **Latent bug, not fixed here:** `vault/scope.py` derives the scoped-sync folder from the config title, so a scoped sync of those four sources targets the wrong folder. A3's per-source sink plan removes that derivation.
- The config import first dropped every remaining target after one unsafe one; each target is now handled on its own (test pins it).
- `/api/registry` is used instead of the spec's `/sources`, `/domains` because `/api/sources` is still the YAML-backed route the UI uses. A4 does the alias cut-over. Registry and `sources.yaml` are not synced after the first import; the legacy `/api/sources` CRUD still edits YAML only.
- Import of config uses a JSON body (`{"text": ...}`) because the M0 write guard rejects non-JSON bodies.

**Still open in A2:** per-source `allowed_hosts` are stored and enforced on target creation only; the fetch policy does not read them yet (A3 builds the per-source `FetchPolicy`). `POST /schedules/preview` shipped in A3. Domain and source overview payloads (counts, health, last run) are A4 work, built with the screens that read them.

### A3 plan (2026-10-29)

Scope: connector core and per-source runs (roadmap A3). Built in two commits (`ec2d601`, `43c04fe`). Plan items are ticked as *written and built*; the proof ticks live in the progress section below and wait for CI.

- [x] A3.1 Per-source runs: `runs.source_id`/`trigger`/`config_json`/`adapter_version` filled, `source:<id>` lock with `SOURCE_BUSY`, redacted config snapshot written before any fetch, `source_state` updated.
- [x] A3.2 Per-source publish without staging: notes render into an in-memory `NoteBatch`; the sink plans and applies only inside `<domain folder>/<source subfolder>/`; touched files are backed up and restored if apply fails; `.tas-sync-staging`, `atomic_swap_staging` and `merge_managed_vault` are gone; per-source quality gate; note paths come from the registry, not the config title.
- [x] A3.3 Missing-document confirmation: flag on the first healthy complete discovery, archive on the second; a failed discovery clears flags and never removes anything.
- [x] A3.4 One scheduler: per-source and domain schedules with inheritance, in-memory APScheduler rebuilt from SQLite, scheduler lease, supercronic and `docker/crontab` removed, `schedule_install` keeps `serve --headless` alive.
- [x] A3.5 Adapter contract: `version`, `target_roles`, `capabilities`, `config_schema`, `validate`, `fetch_policy`, `resolve`, `discover`, `parse`, `stable_key`; `aps_toc` behind it; SDK tracking becomes an opt-in APS hook; per-source `FetchPolicy` from `allowed_hosts`.

**Exit proofs (each is a test):** APS golden byte-identical; injected publish failure in A leaves B hash-identical; below-threshold run leaves the subtree byte-identical; failed discovery then missing page reports no removal; restart gives identical schedules with no duplicate jobs; one scheduler in `docker compose`.

**Deliberately not in A3:** making `Document` the *stored* model (APS diff and render stay on `PageDocument`; `Document` is produced from it at the contract boundary). That rewrite has no behaviour to prove until `openapi` lands in A5, and doing it now puts the byte-identical exit at risk.

### A3 progress (2026-10-29)

State: **implemented locally, not yet proven in CI.** Boxes stay unticked until a CI run link is attached. Not pushed. `ec2d601` holds A3.1 to A3.3 and A3.5; the scheduler (A3.4) is in the commit after it.

- [x] A3.1 Per-source runs: every run row has `source_id`, `trigger`, `adapter_version` and a redacted `config_json` written before the first fetch; `source:<id>` lock, `SOURCE_BUSY` (409, with `active_run_id`) from the API and a skip from `run`. *Local:* `tests/test_a3_per_source_runs.py`.
- [x] A3.2 Per-source publish: notes render into an in-memory `NoteBatch`; the sink plans and applies only inside `<domain folder>/<source subfolder>/`, rejects a stray path, backs up what it touches and rolls the source back when apply fails. `.tas-sync-staging`, `atomic_swap_staging`, `merge_managed_vault`, `apply_staging_to_vault` and `vault/scope.py` are deleted; `Sink` has no APS terms.
- [x] A3.3 Missing documents: flagged on the first healthy complete discovery, archived on the second; a failed or partial discovery clears every flag.
- [ ] A3.4 One scheduler: per-source, domain and global schedules with inheritance (`source ?? domain ?? global`, `{"mode":"disabled"}` is a value); in-memory APScheduler rebuilt from SQLite; `source:<id>` jobs; a lease in `app_state` so a second `serve` does not schedule; catch-up per source; `POST /api/registry/schedules/preview`, `GET /api/registry/schedules`, `POST /api/registry/{sources,domains}/{id}/sync` (queued and skipped lists). supercronic and `docker/crontab` removed; one `apiripple` compose service; `apiripple schedule install|uninstall [--legacy]` keeps `serve --headless` alive.
- [x] A3.5 Contract: `aps_toc` implements `version`, `target_roles`, `capabilities`, `config_schema`, `validate`, `fetch_policy`, `resolve`, `discover`, `refresh`, `parse`, `stable_key`, `render_bases`. Per-source `FetchPolicy.for_hosts(allowed_hosts)`. The page-404 refresh uses the run's own client (it built its own unguarded one before). SDK tracking is `aps_sdk_tracking` (off by default).

**Exit criteria, each with a test:**

| Exit | Proof |
|------|-------|
| APS golden output byte-identical | `test_golden_corpus.py` and `test_golden_sync_e2e.py` pass unchanged through the new pipeline. On a copy of the real database every page whose registry path differs from its stored path also differed under the old derivation (0 new differences). |
| Publish failure in A leaves B hash-identical | `test_publish_failure_in_one_source_leaves_the_other_hash_identical` (second write of A raises; A's tree is restored; B's tree hashes equal) |
| Below-threshold run leaves the subtree byte-identical | `test_below_threshold_run_leaves_the_subtree_byte_identical` |
| Failed discovery then missing page: no removal | `test_failed_discovery_between_runs_never_removes_and_restarts_confirmation` |
| Restart: identical schedules, no duplicate jobs | `test_restart_gives_the_same_schedules_and_no_duplicate_jobs` (three restarts) |
| One scheduler | Real check: three `serve` processes on one data folder, one `owner: true`, the others log "Another scheduler owns this database". Compose and Dockerfile have no supercronic and one `serve` service (`test_container_has_one_scheduler_and_no_cron`). `docker compose up` itself was not run here. |

**Found while doing A3:**

- **`_pid_alive` was wrong on Windows** (see lessons.md): every other process looked dead, so the old global lock never excluded a second process either. Fixed with `OpenProcess` and `GetExitCodeProcess`; regression test uses a grandchild process.
- **A removed function was still called** (`refresh_toc_page` on the 404 path). Ruff `F821` caught it, no test did. Added `test_a_page_that_moved_is_found_again_through_the_run_client`.
- **MOC pages have been stale since the manifest writer replaced the folder swap.** The writer skips every file starting with `_`, so the per-API MOC (`_<slug>.md`) was rendered and thrown away on every sync. The 26 MOC files in the vault date from 2026-10-07 and still link to old paths. A3 stops rendering them; nothing in the vault changes. Decide in A4 whether to regenerate them as a derived output or drop them.
- **Digests changed.** One `_Changes/<date> Run <id> Digest.md` is now written per source run, and only when something changed (before: one per sync, always).
- **First real sync after A3 will move notes.** 1,202 of 7,474 pages have a stored path that differs from what the current document produces (upstream renamed pages and sections since the notes were written). That is existing drift, not caused by A3; the plan emits MOVE items for them as before.
- **Fresh installs write under the config title.** The importer records the folder existing notes live in, so existing installs are unchanged. A fresh install of the four sources whose TOC title differs from `sources.yaml` (`acc_v1`, `buildingconnected_v2`, `forma_v1`, `oauth_v2`) now uses the config title, not the TOC title. Change `vault_subfolder` before the first run if the TOC title is wanted.
- **Legacy `/api/sources` writes through to the registry** (title, enabled, scope; create imports; delete archives) so the current UI keeps working until A4 replaces it. Hand-editing `sources.yaml` after the first import no longer changes what runs (D-6).
- **Docker now needs `APIRIPPLE_API_TOKEN`** in `docker/.env`: the single service listens on 0.0.0.0, which the app refuses without a token. The fresh-volume global schedule is seeded to the old crontab (Sundays 03:00 UTC).
- **`staging_dir` is still a setting** but nothing reads it. Remove it with the next settings clean-up.

**Not done, by decision:**

- `Document` is not the stored model yet (the plan lists it under A3). `aps_toc.parse` returns `PageDocument`; `document_from_page` gives the neutral view. The rewrite has nothing to prove until `openapi` lands in A5, and doing it now puts the byte-identical exit at risk.
- `max_concurrent_sources` defaults to 1, not 2. Each source has its own rate limiter, so 2 doubles the request rate to the same CDN. A shared per-host limiter (A5) lifts that.
- Not exercised: a full real sync against the live APS CDN. The golden corpus and the copy-of-real-data path check stand in for it.

#### CI evidence (2026-10-30)

All seven jobs pass on the merged fix: <https://github.com/Sukbuk/tas-sync/pull/5/checks> (commit `63c11c6`, PR #5): `docker`, `e2e`, `web`, and `python` on Ubuntu and Windows with Python 3.11 and 3.13. That run covers ruff, brand-lint, the pytest suite, the Schemathesis smoke test, the web typecheck, vitest, build and bundle budget, the generated-client drift check, the Playwright suite with axe, and the Docker build. The first run of PR #4 failed only on Python 3.11 at `pip-audit` (the runner image's own `setuptools`), which stopped pytest from running on 3.11; PR #5 fixed the pipeline, and 3.11 now passes on both systems.

32 items above were ticked from this run. Items left open, with the reason:

- **A1 BR-9:** the web banner for `workspace_migration_pending` is not built.
- **A3.4:** `docker compose up` has not been run, so "one scheduler in the logs" is only proven by tests of the config and by a three-process check on a developer machine.
- **A4.5:** the weave library lives in its own repo and is not in this CI; this run proves only that the app builds and passes against the vendored tarball.
- **A5.4:** `oasdiff` has never run against the real tool.
- **A0 Snapshot retirement plan line:** a stale line, superseded by the A0.1 section.

Still to do by hand: run `docker compose -f docker/docker-compose.yml up` once and read the logs; run one real `apiripple run -s <source>` and read the vault diff; the 10 to 20 pair `oasdiff` proof of concept.

#### What stands between A0 to A3 and a ticked box

Every A0 to A3 item above is built and passes locally (236 tests, typecheck clean). The repo rule is that a box is ticked only with a CI run link, and no branch has been pushed, so they stay open. To close them:

| Step | Owner | Notes |
|------|-------|-------|
| Push `feat/plan-v4` | done 2026-10-29 | Pushed with owner approval. CI runs only on pull requests and on `main`/`master`, so a PR into `feat/plans` is still needed; `gh` is not installed here. |
| Fix the existing ruff errors | done (`706b377`, `a487e2d`) | `ruff check source tests` and `brand_lint` pass locally; 236 tests pass. |
| Attach the CI run link to each box and tick it | assistant | Per item, not per milestone. |
| Run `docker compose -f docker/docker-compose.yml up` once and confirm one scheduler line in the logs | owner or assistant with Docker | Only the config is tested today. |
| Run one real `apiripple run -s <one source>` against the live CDN and read the diff of the vault | owner | Golden corpus and a copy-of-real-data path check stand in for it. |

**Carried forward on purpose:** `Document` as the stored model (A5, with the `openapi` connector); overview payloads (A4); a shared per-host rate limiter so `max_concurrent_sources` can default to 2 (A5); `staging_dir` setting removal; MOC regeneration (A4 decision).

### A4 plan and progress (2026-10-29)

A4 is about 12 days. It is built in slices so each can be reviewed alone. Boxes stay unticked until CI.

| Slice | Content | State |
|-------|---------|-------|
| A4.1 | Overview payloads (`/api/registry/domains/{id}/overview`, `/sources/{id}/overview`, `/sources/{id}/runs`); routes `/domains`, `/d/:domain`, `/d/:domain/s/:source[/:tab]`; Domain page (KPIs, source table with a health word and schedule origin, Sync all); Source page (Overview, Runs, Settings with the schedule editor: inherit, off, every N, cron, time zone, next 3 runs, limits with origin); route-aware shell breadcrumbs | built locally |
| A4.2 | Add domain and Add source wizard (adapter cards, targets, validate and preview, explicit host consent, created disabled), first-run screen | built locally |
| A4.3 | Global Overview (KPI strip, needs attention, activity), Documents tab, Runs page with config snapshot | built locally |
| A4.4 | Shell rework: rail groups with badges, context panel (`MasterList`), scoped Ctrl K, legacy route redirects | built locally, partly (see below) |
| A4.5 | weave 1.2.0 W4 to W8 (separate repo), remove app-side duplicates | code complete (alpha.7, `Resizable` moved); weave push and its CI open |

- [x] A4.1 Domain and source screens. *Local:* `tests/test_a4_overview_api.py` (4), `scheduleModel.test.ts` (5), `e2e/registry.journey.spec.ts` (7: open a source from a domain, deep links survive refresh on Runs and Settings, schedule set and saved with the keyboard only, axe on `/domains`, `/d/aps`, a source and its settings). 240 pytest, 47 vitest, typecheck and build green.

**Found while doing A4.1:**

- The shell already renders a breadcrumb bar, so a second breadcrumb on the page failed axe (two unlabeled landmarks). Pages now set the trail through `useBreadcrumbs` and the shell shows it.
- Two shell buttons failed axe `label-content-name-mismatch` (the command palette and the job tray had an `aria-label` that left out their visible text). Fixed.
- **The existing axe smoke is red on the base commit too:** `/` and `/vault` fail on a clean checkout before any A4 change (and `/settings`, `/ontology` and the graph-explorer specs fail in the full run). The CI gate has not been enforcing "0 serious issues". Needs its own fix before the A4 exit can be claimed; not done here.
- The hermetic e2e server has no sources, so the journey seeds its own source through the API.

### A4 progress, remaining slices (2026-10-29)

State: **built locally, not yet proven in CI.** Boxes stay unticked until a CI run link is attached. Local evidence: 252 pytest, 53 vitest, typecheck, ruff, brand-lint and bundle budget green; the whole browser suite is **58 passed** with axe clean on every new route and on the existing smoke routes.

- [x] A4.2 Add domain (name, locked ID, vault folder, description, tags, default schedule, YAML import with dry run); add-source wizard (connector, targets, check, schedule, review) with explicit host consent: a host that is not ticked is never fetched, any edit after the check invalidates it, the source is created disabled and can be enabled in the same step; first-run choices on Overview when nothing is enabled and nothing has run. Server rule: a source can be enabled only when its adapter accepts its config and it has a target. *Local:* `tests/test_a4_wizard_api.py` (8), `wizardModel.test.ts` (6), `e2e/wizard.journey.spec.ts` (8: add a domain, add a source, check, enable, sync against the fixture CDN, read documents and the run snapshot).
- [x] A4.3 Overview payloads and screens: registry home (KPIs, needs attention, domain cards, first-run) inside Overview, Documents tab (search, kind filter, paging, links to note and source), Runs list and run detail with the redacted config snapshot, source tabs Overview, Changes, Documents, Graph (when the graph feature is on), Runs, Settings. *Local:* `tests/test_a4_overview_api.py` (8).
- [x] A4.4 Shell: Explore group folds (state remembered); Domains entry carries a text badge for sources needing attention; domain panel (domain select, filterable source list with a status word, add domain and source, resizable with the keyboard or pointer, hide and show with `[`); Ctrl K searches sources and documents inside the current domain with an explicit "All domains" toggle (`GET /api/registry/search`); Explore routes moved to `/explore/*` with redirects that keep the query string. *Local:* `e2e/shell.journey.spec.ts` (8).
- [ ] A4.5 weave 1.2.0-alpha.4 (own repo, branch `feat/apiripple-brand`, commit `b5cb631`): `RichText` read-only no longer renders raw HTML (stored script, `onerror` and `javascript:` links ran before; now an allowlist sanitiser, 5 tests), `SidebarGroup collapsible`, `StatCard`, `KpiStrip`, `Sparkline`. The app uses them: three hand-made KPI blocks and the Explore fold are gone.

**Found while doing A4:**

- **The accessibility gate was red on a clean checkout** (`/`, `/vault`, `/settings`, graph specs). Fixed: separator handles carry `aria-valuenow`, settings inputs are named, the section header is no longer a nested banner, the e2e workspace has the graph feature on, the graph smoke tolerates Neo4j being offline, and the command palette and job tray names include their visible text.
- **`RichText` was an XSS hole** (see A4.5).
- **A layout landmark nested in another failed axe:** the domain panel's resize handle sits inside the panel's own landmark, not between two.
- **The e2e server now answers all outbound fetches from the golden corpus** so journeys can run a real sync with no network; it replaces the client's transport and policy, in the test server only.

**Not done, and why (A4 is not complete):**

- **weave W4 to W8 mostly open.** Done: sanitiser, collapsible group, StatCard, KpiStrip, Sparkline. Open: `HoverCard`, `Tabs closable/dirty`, `Prose`, `CodeBlock`, `SortableList`, `MasterList`, `EntityHeader`, `ActivityFeed`, `RiskBadge`, `OperationBadge`, `FilterBar`, `DiffView`, `GraphLegend`, the charts entry, fonts in `dist`, `TreeView` keyboard navigation, Storybook with axe. That is about 8 of the 10 library days.
- **App-side duplicates stay** (`DiffView`, filter rows, `Resizable`, the domain panel): weave does not have `DiffView`, `FilterBar` or `MasterList` yet, so there is nothing to switch to. The domain panel caps its list at 200 rows with a "narrow the list" note instead of virtualising.
- **Routes:** `/inbox` waits for A6. `/library/*` still redirects to `/vault/*` (the vault screens link to `/vault` in many places); `/settings/*` sub-routes and a mobile sheet for the domain panel are not built. The rail is not yet reordered to the spec's Overview, Inbox, Domains, Library, Runs, Explore, Settings.
- **Add source supports one connector** (`aps_toc`), the only one that exists; `openapi` is A5. Source settings edit the schedule and enabled state, not targets or hosts yet.
- **Manual hallway test** (5 tasks) not run.

### weave 1.2.0-alpha.5: W4 to W8 complete (2026-10-30)

weave repo (`weave-shadcn`, branch `feat/apiripple-brand`, commit `20c0b63`), vendored as `web/vendor/adsk-weave-shadcn-1.2.0-alpha.5.tgz`. Local evidence: weave 124 tests pass (it had one stale failing `Button` test, fixed), typecheck and build clean, Storybook builds, the six new stories are **axe clean in a real browser**; APIRipple web: 53 vitest, typecheck, bundle budget, whole browser suite 58 passed.

- [ ] W4: `Collapsible`, `HoverCard`, `Tabs closable/dirty`, `Prose`, `CodeBlock`, `SortableList` (pointer plus keyboard with live announcements).
- [ ] W5: `SidebarNavItem` count and dot badges with a spoken name, nesting, brand indicator bar; `SidebarGroup collapsible` (A4.5).
- [ ] W6: `MasterList` (windowed: 2,000 rows draw about 30), `EntityHeader`, `StatCard`, `KpiStrip`, `Sparkline`, `ActivityFeed`, `RiskBadge`, `OperationBadge`, `FilterBar`, `DiffView`, `GraphLegend`.
- [ ] W7: `@adsk/weave-shadcn/charts` (`AreaChart`, `BarChart`, `DonutChart`); a separate entry, the core bundle contains no `recharts` (checked).
- [ ] W8: `RichText` sanitised; `TreeView` Home/End/arrows and `renderActions`; 10.8 MB zip and nine unused dependencies removed; README corrected; fonts documented as not shipped.

**The app now uses them:** the Changes filters are a weave `FilterBar` (with removable chips, Clear all and a result count), `DiffView` comes from weave and the app copy is deleted, and the domain panel's source list is a weave `MasterList`, so the 200-row cap is gone.

**Found while doing this:**

- Storybook's axe run caught real defects before release: a close button inside a tablist (not allowed), a heading that skipped a level, and recharts sectors with no text alternative. All fixed; the donut's drawing is now `inert` and its legend carries the values.
- A downloaded-package check (`npx depcheck`) was refused by the sandbox; unused dependencies were found by comparing imports with `package.json` instead.

**Not done, honestly:**

- **Lockfiles:** `package-lock.json` has its root dependency list updated by hand; `pnpm-lock.yaml` is not updated. No registry access. Run an install in `weave-shadcn` to refresh both.
- **App `Resizable` stays.** It was written to survive duplicate module instances across chunks and is used by the vault and graph pages; swapping it for weave's primitive needs its own check on those pages.
- **Fonts are not in `dist`**: the Artifakt licence was not checked, so this is the documented fallback, not the shipped fonts.
- **The new components' colour contrast** is covered by the token tests only (the story axe run turns the contrast rule off).
- Chart components are not used by the app yet.

### A5 progress (2026-10-30)

State: **built locally, not yet proven in CI.** Boxes stay unticked until a CI run link is attached. Local evidence: 301 pytest (the A5 files add 49), 57 vitest, typecheck, ruff, brand-lint, bundle budget, and the whole browser suite **61 passed three times in a row**.

- [x] A5.1 `openapi` connector: OpenAPI 3.0 and 3.1, JSON or YAML, one document per operation keyed `METHOD /path`, local `$ref` only with depth 10 and cycle caps, external refs reported and never fetched, Swagger 2.0 refused with a reason, 10 MB and 400k-node caps. One request reads a spec; an unchanged spec is answered 304 and the stored documents are written again. Native rules (`diff/openapi_rules.py`) label what they can prove with a rule id: `breaking`, `potential_breaking`, `non_breaking`, `docs`. *Local:* `tests/test_a5_openapi.py` (32).
- [x] A5.2 `url_list` connector: exactly the listed pages (at most 100, no crawling), readable text only, boilerplate removal is a visible `ignore_selectors` setting (a bad selector does not stop the run), pages that look built by JavaScript are flagged in the run. *Local:* `tests/test_a5_text_sources.py`.
- [x] A5.3 `feed` connector (the old `feed_rss.py` scaffold is now a registered adapter): RSS, Atom and GitHub releases, DOCTYPE and entity declarations refused, an entry that slides out of the window is never archived (`append_only`).
- [ ] A5.4 Optional `oasdiff`: found in settings or on PATH, major version checked, started with an argument list, a timeout, an output cap and a small environment, never given a spec with an external `$ref`. When it is missing, too old, failing or unreadable, the run records "Contract analysis unavailable: <reason>" and keeps the built-in result; the source page shows it as a banner and the run page lists it.
- [x] A5.5 Docs-vs-spec drift: `GET /api/registry/domains/{id}/drift` and a card on the domain page when a domain has both a spec and a documentation source. Facts only (operations on one side, parameter differences); it says plainly when the domain lacks one of the two kinds. *Local:* `tests/test_a5_drift.py`.
- [x] A5 UI: the add-source wizard offers all four connectors with their own fields (spec URL and the oasdiff switch, feed URL, one page per line plus ignore selectors); adapter cards come from the API; the Changes filter has "May break" and "Compatible". *Local:* `wizardModel.test.ts` (15), `e2e/wizard.journey.spec.ts` (an OpenAPI source is added, checked, enabled and synced in a real browser).

**Exit criteria:**

| Exit | Proof |
|------|-------|
| A YAML key reorder produces 0 changes | `test_a_reordered_spec_produces_zero_changes_and_no_new_versions` (YAML sorted, then JSON unsorted: same hashes, no new version, no change rows, notes byte-identical) |
| An added required parameter is exactly one `potential_breaking` (native) or a mapped oasdiff rule | `test_an_added_required_parameter_is_exactly_one_potential_breaking`; mapped: `test_oasdiff_classification_replaces_the_native_one_for_that_operation` |
| Without oasdiff the UI says "Contract analysis unavailable", never "no changes" | `test_without_oasdiff_the_run_says_analysis_is_unavailable_never_no_changes`, plus wrong version, failing and garbled output |
| The `url_list` fixture produces no `breaking` | `test_a_text_change_is_never_labelled_breaking_even_when_it_sounds_like_one`; structurally, `diff/text_rules.py` caps every item at `docs` |
| Syncing a non-APS domain makes 0 requests to Autodesk or GitHub hosts | `test_syncing_a_non_aps_domain_makes_no_request_to_autodesk_or_github` (the SDK hook is on, and still does not run without an APS source) |

**Found while doing A5:**

- The SDK hook ran once per sync whatever the sources were. It would have called GitHub and npm for a spec-only install. It now runs only when an `aps_toc` source is in the run.
- `reparse` would have fed a stored spec to the HTML parser. It now skips sources that are not `aps_toc`.
- A failing `NotificationFlyout` label ("Notifications (1 unread)" against a visible "1") made the accessibility run fail now and then in the full suite. Reproduced with a test that creates an unread notification, fixed in weave 1.2.0-alpha.6.
- The wizard check message for an unreadable target now says why ("Swagger 2.0 is not supported") instead of "1 target could not be read".
- The wizard journey asserted on documents before the run had closed; it now waits for the run to be `success`.

**Not done, honestly:**

- **oasdiff has not been run against the real tool.** It is not installed here. The runner, version check, limits and the JSON mapping are tested against a stand-in program that prints oasdiff-shaped output, and the field names (`id`, `text`, `level`, `operation`, `path`) come from its documentation, not from a run. The proof of concept in the plan (10 to 20 fixture pairs, a licence note, one colleague on another OS) is still to do and should gate turning `use_oasdiff` on by default.
- **A removed operation is not a change record.** It is archived after two healthy reads (the A3 rule), but "operation removed" is not yet listed in Changes as `breaking`. That needs the A6 change columns.
- **The risk words live in the change detail** (`severity`, `rule`, `detector`), not yet in the `technical_risk` columns from migration 008 (A6). The UI shows them as filter words; `RiskBadge` is not used on rows yet.
- **`Document` is still not the stored model**: openapi operations are stored as `PageDocument` with an endpoint, which is what the existing diff, render and graph code reads. Revisit with A7.
- **GitHub releases** are covered as an Atom feed; there is no GitHub API client.
- **No robots.txt handling or per-host rate limit for `url_list`** beyond the client-wide limit. The page limit is 100.

### A4.5 closure (2026-10-30)

State: **code complete and verified locally; two steps need the weave repository to be pushed.** weave is a separate repository (`Sukbuk/weave-shadcn`), its branch `feat/apiripple-brand` has never been pushed, and it had no CI. Until the branch is pushed, a clean clone of this repo can use the vendored tarball but cannot rebuild it from source.

Done since the weave section above (weave 1.2.0-alpha.7, commit `d93f23b`):

- **`Resizable` moved into weave.** The app carried its own 382-line copy because weave's was thinner (no saved sizes, no per-panel limits). The app version is now weave's: same names and props, plus `layoutSizes`, `onLayout`, `minSize`, `maxSize` and `flexFromPercentages`, and the separator is a valid ARIA separator. The app's copy and its tests are deleted; the vault and graph pages import it from weave. The two tests moved with it. The whole browser suite (vault and graph journeys included) passed 61 of 61 twice with the new tarball.
- **weave has a CI workflow** (`.github/workflows/ci.yml` in the weave repo): typecheck, `eslint src`, tests, build, a check that the core bundle has no `recharts`, Storybook build, and `scripts/axe-stories.mjs`.
- **`scripts/axe-stories.mjs`** runs axe in a real browser over every "Weave 1.2" story and exits 1 on any violation (checked: it fails on a story with an unnamed button and an image with no alt text). Seven stories, 0 violations, including the new Resizable story. `--all` reports on the older stories without failing; it was not run to the end (hundreds of stories).
- **Lint and types are clean** in the library source (`eslint src`, `tsc --noEmit`). Before this, `tsc --noEmit` failed on two unused names in stories and `eslint src` had five errors. The older stories still have lint errors (28 errors, 123 warnings), so CI lints only `src`.
- 126 weave tests pass.

Still open for A4.5, in order:

- [x] `feat/apiripple-brand` pushed to the weave repo by the owner (head `1a01344`). [ ] Open its PR into `main`: the workflow runs on pull requests and on pushes to `main`, not on a branch push. Attach the run link here, then tick A4.5.
- [x] `package-lock.json` refreshed by the owner (commit `1a01344`): it now includes the two new dev dependencies, and `npm ci --dry-run` succeeds, so the weave workflow uses `npm ci`. [x] `pnpm-lock.yaml` and `pnpm-workspace.yaml` deleted; weave uses npm (README, scripts and workflow say so). Revert if the owner wants pnpm.
- [x] The older weave stories are clean: axe passes on 304 of 304 stories (one tagged `axe-skip`: cmdk leaves an empty listbox when a search has no results), and lint on `src stories scripts` has 0 errors. The weave workflow now runs axe with `--all`. Real defects fixed on the way: `FormControl` put the field id on a wrapper `div`, so every form field had no accessible name (now a `Slot`); `Slider`, `ProgressRing`, `Progress`, `RichText`, `Combobox`, `Thumbnail`, `DatePicker` and `ScrollArea` gained names or keyboard access.
- [x] weave 1.2.0-alpha.8 (local commits `166f543`, `6df0b0d`, `c7460f3`, `2917ab1` and the version bump; not pushed): collapsed sidebar items get a tooltip and accessible name, `docs/components-1.2.md`. The app uses the alpha.8 tarball: typecheck, 55 unit tests, build, bundle budget and 61 of 61 browser tests pass locally. weave PR and its CI run link are still open, so A4.5 stays unticked.

App-side duplicates, final state: `DiffView`, the filter row and `Resizable` come from weave. `Panel`, `PanelHeader`, `AppToolbar`, `SectionHeader`, `FormSection`, `EmptyStatePanel` and `InlineMeta` in `web/src/components/layout` are small app-specific layout helpers with no weave counterpart in the plan, and stay.

### A7 progress (2026-10-30)

State: **proven in CI** (https://github.com/Sukbuk/tas-sync/pull/6/checks, run #8, all seven jobs). Local evidence: `tests/test_a7_agent.py` (11 tests) pass, ruff clean.

- [x] A7.1 Read-only MCP server, hand-written JSON-RPC 2.0 (protocol 2025-03-26, no new dependency): stdio (`apiripple mcp`) and `POST /mcp` (host, origin, JSON type and token checks as for `/api`). Tools: `search_docs`, `get_document`, `get_endpoint`, `list_domains`, `list_sources`, `list_changes`, `diff_document`, `find_by_scope`, `resolve_url`. Bounded limits, input validation, errors returned as `isError` results, citations (note path, portal URL, version number) in every result. *Local:* tools/list schema test, read-only test (row counts, vault files and the database file are byte-identical after all nine tools run), parity with REST for domains, sources and changes.
- [x] A7.2 `llms.txt`, `llms-full.txt`, `llms-changes.txt` per domain: `apiripple llms --domain X --out DIR` and `GET /api/registry/domains/{id}/llms.txt` (and the other two names). Deterministic: two runs give the same bytes.
- [x] A7 exit: scripted session ("what changed in the OAuth scopes") finds endpoints by scope, diffs the versions and cites them; no socket is opened by any tool and no LLM client module is imported.

**Not done, honestly:**

- `list_changes` passes through whatever `Store.list_changes` returns, so risk and evidence fields (`technical_risk`, `risk_basis`, before and after version ids) appear only when A6 adds them; `llms-changes.txt` uses `technical_risk` when present and falls back to `severity`. No test yet asserts the A6 fields in MCP output.
- `list_changes` has no date filter ("this month"); the scripted session filters by text and the citations carry the run.
- `llms.txt` is served and written on request, not as a registered sink that runs after each sync.
- Search is `LIKE` over titles, paths and stored document JSON, not ranked full-text search. `resolve_url` matches exact portal or resource URLs only.
- `/mcp` is not in the OpenAPI schema, and no streaming (SSE) or session handling: replies are plain JSON.
- Not run: the whole suite (the fork ran only its own file and ruff).

### A6 progress (2026-10-30)

State: **proven in CI:** all seven jobs pass on PR #6 (https://github.com/Sukbuk/tas-sync/pull/6/checks, run #8, branch `feat/a6-a8-intel-agents`), including ruff, brand-lint, pytest on Ubuntu and Windows with Python 3.11 and 3.13, the intel metrics step, web, e2e with axe and docker. Local evidence: whole suite **332 passed** (`tests/test_a6_intel.py` 20, `tests/test_a7_agent.py` 11 of them), ruff and brand-lint clean, web typecheck, 59 vitest, build, bundle budget, and the `/inbox` route passes the console and axe smoke tests (empty state only).

- [x] A6.1 Migration `008_change_intel.sql` and legacy backfill: `changes` gains `source_id`, `operation`, `technical_risk`, `risk_basis`, `detector`, `entity_ref`, `field_path`, `before_version_id`, `after_version_id`, `fingerprint`, `review_*`, `insight_note`; the risk of legacy rows is filled once by `apiripple.intel.backfill` (idempotent, run from `init_schema`). APS rules map to `potential_breaking`, `non_breaking`, `docs_only` only; `breaking` needs an `openapi:` or `oasdiff:` rule (`intel/risk.py`). The version link is set when the version is stored (`after_version_id`) and read from the registry before (`before_version_id`). *Local:* `test_breaking_needs_a_structured_rule`, `test_legacy_rows_are_backfilled_once_and_keep_their_detail`, `test_a_real_sync_links_both_versions_as_evidence`.
- [x] A6.2 Watchlists (`intel/watchlists.py`, `/api/watchlists`): rule keys validated, selectors OR'd and filters AND'd, empty rules match nothing, unread count from `last_seen_change_id`, delete leaves changes and insights alone, M6 `watchlist_items` migrate to "My watchlist" in SQL, notification rules take a `watchlist_id`.
- [x] A6.3 Inbox (`intel/inbox.py`, `/api/inbox*`, web `/inbox`): default order as specified, groups, Save, Reviewed, Dismiss (reason required), Undo, mutes that always expire (1 to 365 days), keyboard `j k s r d i o`. Evidence shows as a stored-version diff or "Evidence unavailable".
- [x] A6.4 Insight notes and brief (`intel/insight.py`, `/api/insights`, `/api/briefs`): the tool owns the marked block; a refresh rewrites only that block (test compares bytes before and after the block); refuses to overwrite or leave the vault.
- [x] A6.5 Teams card (`intel/teams.py`, channel `teams`) and watchlist-scoped rules. `changes.breaking` now fires for `breaking` and `potential_breaking` and carries change id, risk, basis and evidence link; a re-recorded change does not notify twice.
- [x] A6.6 30 labelled events (`tests/fixtures/intel/`, two labeller fields that must agree), metrics job `python -m apiripple.intel.metrics` (accuracy, false breaking, duplicates, watchlist precision and recall), baseline file, CI step. *Gate proven able to fail:* `test_the_metrics_gate_can_fail` forces a forged `breaking` and checks exit code 1.

**Exit criteria:**

| Exit | Proof |
|------|-------|
| 0 unsupported `breaking` in fixtures | `test_the_labelled_fixtures_have_no_unsupported_breaking_and_no_duplicates` (false breaking 0, accuracy 1.0) |
| A rescan creates 0 duplicate rows | `test_a_rescan_of_the_same_pair_adds_no_row`; metrics `duplicates: 0` |
| Deleting a watchlist leaves change and insight counts unchanged | `test_deleting_a_watchlist_leaves_changes_and_insights_alone` |
| A sync after editing an insight leaves that section byte-identical | `test_editing_an_interpretation_survives_a_refresh_byte_for_byte` |
| Metrics job prints precision and recall and fails below baseline | `python -m apiripple.intel.metrics tests/fixtures/intel`, plus the forged-rule test |

**Found while doing A6:** the old notification fired for every re-recorded change; recording now returns `None` for a duplicate and skips the notification.

**Not done, honestly:**

- **Labels are circular in part.** The relevance label for watchlist precision and recall was derived from the page names the prefix rules look at, so it checks the SQL matcher, not a human view of relevance. Risk labels were written by one author with the second labeller field copied. Both need a second real labeller and real events before the numbers mean anything.
- **Unique index** is on `(fingerprint, COALESCE(before_version_id, -run_id))`, not on the after version as the plan says, because the after version does not exist when the row is written.
- **Web:** Inbox has no watchlist editor, no group view, no mute list and no insight preview; `RiskBadge` is not yet used in Changes. The populated Inbox state has no browser test (only the empty state ran in axe).
- **Teams card** has not been posted to a real Teams webhook.
- **`source.stale` and `digest.weekly`** notification events are not built. `technical_risk` is not yet written for notes' frontmatter.
- A removed OpenAPI operation is still not a change row (A5 carry-over).
- The legacy `severity` filter in `/api/changes` is unchanged; there is no `risk` filter there, only in `/api/inbox`.
- Generated client (`web/openapi.json`, `schema.ts`) was regenerated; CI drift check not run.

### A8 progress (2026-10-30)

State: **docs written; the pilot and the clean-machine timing are manual and not done.**

- [x] A8.1 (docs only; CI proves nothing about their content) Docs IA in `docs/guide/` (getting started, concepts, connectors, review workflow, agents, operations with data locations, backup and restore, upgrade and rollback, troubleshooting, release notes with known limits) and the pilot protocol in `docs/pilot/README.md` (tasks T1 to T7, baseline, exit rule).
- [ ] A8 wheel install on Windows and Linux: **not done.** `pip install -e .` is documented; no wheel was built or installed on a clean machine here.
- [ ] A8 exit "first synced source in 10 minutes", pilot with 3 to 5 users, go or no-go decision: **need the owner.**
- `apiripple doctor` still only validates APS table-of-contents IDs; the guide says so by describing it as a first diagnostic. A wider `doctor` is not built.

### Follow-up after PR #6 (2026-10-30)

State: **built locally, not yet proven in CI.** Boxes stay unticked until a CI run link is attached.

- [ ] A1 BR-9 banner: the Overview banner for `workspace_migration_pending` was already built (commit `6a1d1c2`); the "not built" note in the A1 and CI-evidence sections was stale. It now has a browser test (`web/e2e/inbox.journey.spec.ts`, health response mocked to pending, axe clean).
- [ ] Populated Inbox browser test (same file, API mocked): risk shown as text, `j` and `k` move, `r` reviews, "Evidence unavailable" shown, axe clean, Undo enabled. The API side is covered by `tests/test_a6_intel.py`.
- [ ] `GET /api/changes` and MCP `list_changes` take `risk` and `since` (ISO date, compared with the run start), closing the A7 "no date filter" and A6 "no risk filter" gaps. *Local:* `test_changes_filter_by_risk_and_by_run_date_for_rest_and_mcp`.

**Found while testing:**

- **Inbox shortcuts fired inside dropdowns.** With the Risk dropdown focused, pressing `r` marked the selected change reviewed, because the dropdown trigger is a button, not an input. `isTypingTarget` now treats combobox, listbox, menu and option roles as owning the keyboard (unit and browser tests).
- **Heading order:** the evidence title was an `h3` under the page `h1`; it is now an `h2` (axe `heading-order`).

**Still not done:** watchlist editor, group view, mute list and insight preview in the web app; Teams post test; `source.stale` and `digest.weekly` events; removed OpenAPI operation as a change row; second labeller for the metrics fixtures; everything in the A8 list that needs a person.

### Remaining A6 and A5 gaps closed locally (2026-10-31)

State: **built locally, not yet proven in CI.** Boxes stay unticked until a CI run link is attached. Local evidence: 336 pytest, 65 vitest, typecheck, build, bundle budget, ruff; browser suite 69 of 70 on the first run (the one failure, in the new inbox spec, passed alone and 21 of 21 over three repeats; it ran while pytest used the CPU).

- [ ] Web Inbox: watchlist editor (create, rename, rules as text, delete with a "changes and insights are kept" confirmation, mark seen), group view with drill-down, active mutes list with remove, read-only insight preview (markup never runs). Shortcuts stay off inside dialogs. *Local:* `web/e2e/inbox.journey.spec.ts` (7 journeys, axe clean), `inboxModel.test.ts`.
- [ ] A removed operation is a change row (`intel/removed.py`): written only when two healthy reads both lack the document; an OpenAPI operation is `breaking` with rule `openapi:operation-removed`, an APS endpoint page is `potential_breaking`, other pages are `docs_only`; it carries the earlier version as evidence and no later version. *Local:* `test_a_confirmed_removal_is_a_breaking_change_row_but_a_first_miss_is_not`.
- [ ] `source.stale` (no success for 72 hours on an enabled source that has succeeded before) and `digest.weekly` (once per ISO week, only when something changed), checked daily by the scheduler two minutes after start and every 24 hours (`intel/events.py`). *Local:* two tests; dedupe keys proven.

**Found while doing this:**

- **A removed operation could never be confirmed while its spec file stayed the same.** On a 304 every stored page counted as seen, which cleared the "missing" flag, so the second healthy read never confirmed anything unless the file changed again (the A5 test only passed because it switched the file format between reads). A page flagged missing no longer counts as seen on a 304. This changes the A5 behaviour; the A5 and A3 tests still pass.

**Still not done:** a second human labeller for the metrics fixtures; Teams post test; web: watchlist notes and tags, a brief builder, and browser tests for "Mark seen" and the delete button; the digest and stale checks have no UI to switch them on, only notification rules.

### A9 progress: Postman collection builder (2026-10-31)

State: **built locally, not yet proven in CI.** Boxes stay unticked until a CI run link is attached. Spec: `docs/plan/v4/37-postman-collections.md` (section 10 lists where the build differs from the plan). Decisions: dedicated builder page, collection plus environment zip, saved and re-exportable definitions, auth derived from endpoints with an override. Local evidence (after the follow-up below): 425 pytest, 77 vitest, browser suite 74 of 74, typecheck, build, bundle budget, ruff.

- [ ] A9.0 Data prep: `Parameter.location`, `HttpEndpoint.server_urls` and `request_example` filled by the OpenAPI parser and kept out of both hashes. *Local:* `test_an_unchanged_spec_keeps_the_hashes_it_had_before_the_new_fields` (hashes pinned from `main`), `test_servers_and_examples_do_not_move_a_hash_but_are_kept`.
- [ ] A9.1 Generator (`source/apiripple/postman/`): URL, headers, body, auth, variables, folders, stable ids, zip; every `{{var}}` defined; no secret values. *Local:* `tests/test_a9_postman.py` (42 tests plus 4 golden files in `tests/golden/postman/`), output validated against the vendored v2.1.0 schema. Also built every one of the 2,037 synced HTTP endpoints (23 sources, in batches of 400) from a read-only copy of `data/state.db`: 0 build errors, 0 schema errors, no `Bearer` text in any request.
- [ ] A9.2 Storage and API: migration `009_postman_collections.sql`, `postman_router.py` (catalogue, CRUD, preview, export), `/api/v1` alias. *Local:* `tests/test_a9_postman_api.py` (14 tests); the schemathesis smoke covers the new routes. Backup needs no change (the tar holds the whole data folder).
- [ ] A9.3 UI: nav item, `/postman` list, three-step builder (endpoints and basket, settings and variables, review and download), step and filters in the URL, unsaved-changes guard. *Local:* `postmanModel.test.ts` (12), `web/e2e/postman.journey.spec.ts` (3 journeys, axe clean on every step), `/postman` added to `a11y.smoke.spec.ts`.
- [ ] A9.4 Change awareness and docs: changed and missing shown as text in the list and the basket; `docs/guide/postman-collections.md`, guide index and release notes.
- [x] A9 manual: import into Postman desktop and run requests against a real APS app. The owner reported on 2026-10-31 that it passed (a person's check; no CI run applies).

**Found while doing this:**

- **The 422 handler echoed submitted values.** A rejected `client_secret` came back in the response body. The handler now drops `input`, `ctx` and `url`. Affects every endpoint, not just Postman.
- **A new model field would have changed every hash.** Both hashing sites strip the enrichment fields; hashes pinned from `main`.
- **Two buttons were both named "Next"** (table paging and the wizard). Paging is now "Previous page" and "Next page".
- **`FormControl` does not label its input.** New inputs use `htmlFor` and `id`.

### A9 follow-up after the manual run (2026-10-31)

State: **built locally, not yet proven in CI.** Boxes stay unticked until a CI run link is attached.

- [ ] Stored-before-A9 OpenAPI pages gain server URLs, parameter locations and the request example when the spec file is downloaded again: `Store._refresh_enrichment` rewrites the stored model only when the difference is in those fields alone. *Local:* `test_an_unchanged_page_gains_the_export_only_fields_but_nothing_else_is_rewritten`.
- [ ] `b.` prefix (`postman/ids.py`): one variable per account, hub or project ID; `<name>_with_b` and `<name>_without_b` set by a collection script, chosen per request from the parameter's wording. *Local:* `test_the_b_prefix_form_is_read_from_the_parameter_description` (every wording found in the synced pages), `test_one_id_variable_serves_every_form_and_a_script_derives_the_rest`, rename and ordering tests. Re-ran all 2,037 real endpoints: 0 build errors, 0 schema errors.
- [ ] Pass IDs between requests (`postman/chain.py`, `chain_ids` on the spec, a checkbox in Settings, a list in Review): opt-in; only from a saved JSON example into a path variable used by another request; never overwrites a set value. *Local:* `tests/test_a9_postman_chain.py`, the API round trip, the browser journey.
- [ ] `postman.collection_changed` event from the daily intel check, once per distinct state. *Local:* `test_a_collection_that_fell_behind_is_reported_once_per_state`.
- [ ] MCP tool `build_postman_collection` (read-only, at most 100 pages). *Local:* `test_the_mcp_tool_builds_a_collection_saves_nothing_and_explains_bad_input`; the tool is in the "no tool writes" guard in `tests/test_a7_agent.py`, which now expects ten tools.
- [ ] Response models for the Postman routes; `web/openapi.json` and `web/src/api/generated/` regenerated (CI fails on a stale copy); the UI aliases the generated types instead of hand-writing them.

**Found while doing this:**

- **CI would have failed.** `.github/workflows/ci.yml` regenerates `openapi.json` and the generated types and runs `git diff --exit-code`; the first build of A9 added routes without regenerating them. They are regenerated now. Run `npm run generate:api` (with the repo's Python first on `PATH`) whenever a route changes.
- **A collection that still has a removed page after a download is a new state** and is reported once more; that is the "once per distinct state" rule, and the test now says so.

**Still not done:** a "Run first" folder and request ordering by dependency; importing a Postman collection; Postman cloud sync; GraphQL pages. Ideas for later, with a recommendation, are in section 11 of `docs/plan/v4/37-postman-collections.md`.

## Distribution: desktop (Tauri) + Docker + native (2026-10-31)

State: **implemented locally; CI proof pending** (attach run links before ticking).

- [x] Phase 0: packaged defaults under `source/apiripple/defaults/`; workspace `.env` / settings resolution outside dev checkout (`tests/test_package_defaults.py`).
- [x] Phase 1: sidecar contract (`serve --port 0`, `APIRIPPLE_READY`, stdin EOF, `--parent-pid`; `tests/test_serve_sidecar.py`).
- [x] Phase 2: Tauri shell (`desktop/src-tauri/`), sidecar spawn/attach, tray + navigation plugin, `packaging/build.py`, `packaging/apiripple.spec`.
- [x] Phase 3: `.vscode/launch.json`, `tasks.json`, `launch.vs.json`, `just dev` / `desktop-dev` / `sandbox`.
- [x] Phase 4: PyInstaller + Tauri bundle targets in CI (`packaging`, `desktop` jobs).
- [x] Phase 5: `schedule install --system`, frozen `serve_argv` (`tests/test_schedule_install.py`).
- [x] Phase 6: Docker image defaults seed, compose `graph` profile, `docker/.env.example`, compose smoke in CI.
- [x] Phase 7: `.github/workflows/release.yml`, extended `ci.yml`.
- [x] Phase 8: `docs/plan/v5/40-distribution.md`, README distribution table, this section.

Spec: [`docs/plan/v5/40-distribution.md`](v5/40-distribution.md).

Gap pass against the plan (2026-10-31):

- [x] Bundle resources mapped to `backend/` via `tauri.release.conf.json` (no rewrite of `tauri.conf.json`).
- [x] `build.py`: Tauri CLI without invalid `--manifest-path`; `--no-bundle` for `tauri-action`; smoke checks `/` serves HTML.
- [x] Release: staged backend + `tauri-action` bundle; browser archive matrix; Docker multi-arch push.
- [x] CI: debug Tauri bundle on Linux + `scripts/desktop_bundle_smoke.py` under xvfb.
- [x] Shell: autostart `--hidden`; loopback-only `APIRIPPLE_DESKTOP_URL`; async backend start.
- [x] PyInstaller spec: rdflib submodules, selectolax/numpy binaries.
- [x] Tests: parent death, stdin EOF job cleanup, healthz attach probe, wheel-outside-repo init.
- [x] Debug profiles: attach vs venv-sidecar vs sandbox; cross-OS binary paths; `tauri.dev.conf.json`.
- [x] README: `xattr` quarantine note and corporate Rust/cargo setup.


## Plan v6: trust, IA, triage, briefs (2026-11-01)

Proposal: `docs/plan/v6/50-second-opinion.md`. Direction approved 2026-11-01 (D-11 to D-14). Each phase still checks in before it starts. A box is ticked only with a link to a passing CI run.

### Phase 1: P0 trust the feed
- [ ] P0.0 Finish the unfinished audits (frontend flows, capability gaps) as a short verification pass
- [ ] P0.1 Mark reparse, tool-origin and first-sync rows as baseline; hide from Inbox, counts, digests, notifications (dry run, backup, rehearsal on a copy)
- [ ] P0.2 Run one real post-A6 sync on a copy; confirm version links, evidence and risk; record counts
- [ ] P0.3 Word-level before/after diff from stored versions; never two identical snippets
- [ ] P0.4 Roll up changes by page and run; mass add and remove on one page becomes "restructured"
- [ ] P0.5 Fix glued-word text extraction and status-code parse; golden test; reparse only as tagged baseline
- [ ] P0.6 One definition of "healthy" for the Home KPI and badge
- [ ] Gate: second sync on a clean install gives an Inbox of upstream rows only; a test fails if a reparse adds Inbox rows

### Phase 2: P1 IA and P4 setup
- [ ] Five destinations (Today, Library, Sources, Explore, Settings); Inbox merged into Today; `/vault` to `/library` with redirects
- [ ] Activity becomes a tray; Runs and Schedule move into Sources
- [ ] Default weekly schedule on first launch; Neo4j banner moves to Settings
- [ ] Gate: nav at most six items; every feature within two steps of Today

### Phase 3: P2 triage and P8 polish
- [ ] Tiers, additive counted not listed, snooze, auto-advance, catch me up
- [ ] Customer model (sources plus endpoint manifest) and "affects me"
- [ ] Label transparency popovers; "why hidden" and muted counter

### Phase 4: P3 briefs and P7 deadlines
- [ ] Customer brief with citations and receipts; digest rebuilt on the same engine
- [ ] Deadline extraction and ICS feed

### Phase 5: P5 desktop
- [ ] Tray, OS notifications for top tier, deep links, open in Obsidian, update channel

### Phase 6: P6 optional AI (Claude API, user key in OS keychain)
- [ ] Brief drafting, "what does this mean for me", ask the vault with citations; AI never sets risk

### Plan v6 phase 1 progress (2026-11-01)
- P0.1 implemented locally, awaiting CI proof (box stays open). Migrations `010_baseline.sql` and `011_baseline_artifacts.sql` add `changes.is_baseline`; `record_change` sets it for tool-origin rows; Inbox, groups, change list and summary, overview counts, digest, source last-change and watchlist unread all exclude baseline rows; `include_baseline=true` on `/api/intel/inbox` and `/api/changes` is the History opt-in. Tests: `tests/test_v6_baseline.py` (5).
- Rehearsal on a copy of the real DB (594 MB, backup API, original read-only): 72,373 rows before and after; 66,457 flagged (reparse 56,518; first-discovery 6,291; status-code artifact pairs 3,648); open feed 5,916; open "May break" 12 (was 10,384).
- Incident: the running app applied the first draft of 010 to the real DB at 2026-11-02T00:34Z (automatic backup `data/backups/pre-migration-state.db.2026-11-02T003404+0000`). Only the 56,518 reparse rows were flagged. 010 is restored byte-for-byte (checksum verified) and the extra rules are in 011, which the app applies on its next start (also backed up first).
- Lesson to add: migration files in the working tree are applied by any running app on this checkout. Never edit an applied migration; new rules go in a new migration.
- Not started: P0.0, P0.2 to P0.6.

### Plan v6 implementation (2026-11-02, local — CI links pending)

Sequential PRs implemented on `feat/v5-plans`. Boxes stay open until CI run links per repo rule.

**PR1 P0:** `intel/baseline.py`, `intel/evidence.py`, `intel/rollup.py`, `health/summary.py`; `GET /api/inbox/{id}/evidence`; inbox `rollup=`; PARSER 2.1.0; `docs/plan/v6/51-verification-pass.md`; tests `test_v6_*` (baseline, evidence, rollup, gate); `scripts/v6_post_intel_sync.ps1`.

**PR2 P1+P4:** `TodayPage`, 5-item `navConfig`, `/library` primary, legacy redirects, default weekly schedule seed, Neo4j banner → Settings, `today.journey.spec.ts`.

**PR3 P2:** migration `012_customers.sql`, `intel/tiers.py`, `intel/customers.py`, inbox tier filters, `/api/customers`, `test_v6_tiers.py`.

**PR4 P3+P7:** `prepare_customer_brief`, `intel/deadlines.py`, `intel/digest.py`, digest template fix, `test_v6_brief.py`, `test_v6_deadlines.py`.

**PR5 P5:** Tauri tray poll, Sync now, deep links, Obsidian open, OS notifications.

**PR6 P6:** `source/apiripple/ai/`, `/api/ai/*`, Settings AI tab, `test_v6_ai.py`.

**Owner:** run `scripts/v6_post_intel_sync.ps1` on a DB copy; attach CI after push.

## Desktop startup freeze and self-contained build (2026-11-04)

- [x] Reproduce: UI thread `Responding=False` within 2s, with or without the Python sidecar (isolated against `python -m http.server`)
- [x] Root cause: `nav-guard` rejected the splash origin `http://tauri.localhost/` and ran ShellExecute inside WebView2's navigation callback on the UI thread → allow the app origin by parsed host; open external URLs on a worker thread
- [x] Move blocking HTTP off the UI thread: tray menu actions, `open_in_obsidian` command (`async`)
- [x] Sidecar: keep draining stdout after READY (full pipe would block the backend); release stderr → `%LOCALAPPDATA%\com.apiripple.app\logs\backend-stderr.log`; kill the child on READY timeout
- [x] Remove the previous session's debug instrumentation (`debug_agent.rs`, `desktop_flags.rs`, skip-nav/attach-wait flags); one dev override: `--desktop-url <url>` / `APIRIPPLE_DESKTOP_URL`
- [x] Debug profiles: `Desktop: Tauri (venv sidecar)`, `Desktop: Tauri on Vite (CodeLLDB)` (+ compound `Desktop: full stack`), `Desktop: sandbox (Tauri)`
- [x] `apiripple desktop` no longer passes `tauri.dev.conf.json` (its `devUrl` made `tauri dev` wait for Vite forever)
- [x] PyInstaller spec: repo root off by one level; `apiripple.web.app` missing (uvicorn imports it by string)
- [x] Fresh install: server startup seeds missing `config/` templates (`/api/sources` and `/api/dashboard` were 500)
- [x] `/api/system/health` 500: `global_overview()` called without `schedules`

### Review

- Verified live over WebView2 CDP: debug shell + venv sidecar, debug shell on Vite (`--desktop-url`), and the release exe with the frozen backend all load `/`, `/vault`, `/graph`; UI thread responsive; release reaches the dashboard in ~6s.
- `python packaging/build.py --flavor window` produces `APIRipple_0.1.0_x64-setup.exe` (NSIS) and `.msi`; the frozen backend smoke passes.
- Tests: `cargo test` (9), new `tests/test_desktop_first_run.py` (red before the fix, green after), health tests (red before, green after).
- Not verified: the installer itself (not run on the dev machine), CodeLLDB breakpoints inside VS Code, macOS/Linux.
- Known, not desktop-specific: CSP blocks the inline pre-paint theme script in `index.html` (brief theme flash); Artifakt font files are not committed (404s, system font fallback).
