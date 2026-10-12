# 01 — Bug Audit & Fix Plan

Status: proposed · Date: 2026-10-12 · Scope: `source/tas_sync` (backend), `web/` (frontend), `docker/`
Method: read-only code audit (every backend module + every frontend page); `pytest` = 6 passing; several claims verified with small scripts (settings precedence, graphml export, FastAPI content-type). Docker findings are from reading, not building.

Severity: **Critical** = data loss / app unusable · **High** = wrong results or security · **Medium** = degraded behaviour · **Low** = hygiene.
Each fix is mapped to a phase in [00-roadmap.md](00-roadmap.md).

---

## A. Backend

### Critical

| ID | Location | Defect | Failure scenario | Fix | Phase |
|----|----------|--------|------------------|-----|-------|
| B-C1 | `web/jobs.py:91-118`, `sdk/tracker.py` | `_run_job` is `async` but calls blocking `reparse_all`, `rebuild_graph`, `push_to_neo4j`, `export_*`, Store calls, httpx.Client directly on the event loop. | Click "Push Neo4j" → whole server freezes (SSE, health, cancel). UI looks hung. | Run job bodies via `asyncio.to_thread`; bridge events with `loop.call_soon_threadsafe`. | P0 |
| B-C2 | `store/db.py:167-180,800-811`, `jobs.py:139-164` | Stale `jobs` rows (`running`) are never recovered; `active_job()` stays non-null → every enqueue returns `busy` forever. `_worker_loop` has no try/except; one `database is locked` kills it. | Server killed mid-job → app can never run a job again without hand-editing SQLite. | Startup recovery for `jobs` (mark `interrupted`); wrap worker body; start worker in app lifespan. | P0 |
| B-C3 | `routers/config_router.py:19-73`, `run.py:209`, `vault/emit.py:60-73` | `PUT /api/config` accepts any `vault_dir/staging_dir/data_dir/config_dir`; sync `rmtree`s staging and swap deletes the old vault. No auth, no Host check. | `PUT {"staging_dir":"C:\\Users\\me\\Documents"}` then run sync → folder deleted. | Validate paths (must be empty or contain a tool-owned marker file), forbid path overlap, API token + Host/Origin check. | P0 |

### High

| ID | Location | Defect | Fix | Phase |
|----|----------|--------|-----|-------|
| B-H1 | `graph/neo4j_store.py:165-181` | Cypher read-only guard is a substring blacklist. Bypass: `CREATE(n)`, `CALL apoc.cypher.doIt`, `LOAD CSV`; false positives: `'offset '`, `'create asset'` (many APS titles start "Create"). Result pulled fully into memory, no timeout. | Use `session.execute_read` / `READ_ACCESS`, dedicated read-only Neo4j user, query timeout, `result.fetch(limit)`, allowlist `CALL`. Drop substring check. | P0 |
| B-H2 | `config.py:98-104` | Source order makes `settings.yaml` beat env vars (verified), contradicting SPEC/`.env-example`; `_env_locked()` reports wrong state; breaks Docker `TAS_NEO4J_URI`. | Order sources `init, env, dotenv, yaml`; add precedence test. | P0 |
| B-H3 | `docker/Dockerfile`, `config.py:13-19`, `docker-compose.yml` | `pip install .` → `_repo_root()` resolves to site-packages; config/templates not found. `/staging` has no volume; renaming a mount point → EBUSY/EXDEV; swap never works in Docker. | Set `TAS_CONFIG_DIR`, ship templates as package data; put staging on same FS as vault; make swap copy/sync based. Add TAS_NEO4J_* + `depends_on` to compose. | P1 |
| B-H4 | `run.py:274-347` | Failed runs never `finish_run` (stay `running`, later relabelled `interrupted`). Success ratio uses `pages_total` (pages attempted) → after cancel or a failed TOC source ratio ≈100% and a partial staging dir replaces the whole vault. | try/finally → always `finish_run`; ratio vs `len(pages)`; never swap on cancel; abort if any enabled source failed discovery. | P0 |
| B-H5 | `run.py:150-160` | Fetch failure → note not re-emitted → page vanishes from vault (up to 5% silently). | Emit from latest snapshot on failure (as 304 branch does). | P1 |
| B-H6 | `ontology/project.py:475-506`, `store/db.py` | `clear_graph`, `bulk_load_graph`, `rebuild_entity_fts` are 3 transactions; failure leaves empty graph. `first_seen` reset every rebuild. | Build in memory, clear+load+FTS in one transaction; preserve `first_seen`. | P1 |
| B-H7 | `web/scheduler.py:59-65` | APScheduler runs sync `_job_runner` in a thread: `asyncio.run` on throwaway loop; worker task created on that loop dies; `EventBus.publish` from foreign thread is not thread-safe. Worker not started at startup. | Make runner `async def` or `run_coroutine_threadsafe(main_loop)`; start worker at startup. | P0 |
| B-H8 | `graph_router.py:80-83`, `system_router.py:100-124` | `/api/graph/rebuild` and `/api/export/{fmt}` bypass the job queue → race `clear_graph` vs `bulk_load_graph`; concurrent export writes same file. | Route through `enqueue_job`; serve exports as static artifact of a finished job. | P1 |
| B-H9 | `ontology/export.py:20-45` | GraphML crashes: `add_node(id, label=…, **props)` duplicates `label`; `None` values rejected. Cypher export is not valid Cypher (double-quoted JSON keys, nested values). | Namespace props, stringify/filter non-scalars, test round-trip. | P1 |
| B-H10 | `routers/*`, `web/app.py`, `cli.py:108-114` | No auth/CORS/Host check: CSRF on body-less POSTs (`/api/graph/rebuild`, cancel, validate) and DNS rebinding. `ui_bind_host` persisted but ignored; `--host 0.0.0.0` exposes C3. | Local API token (printed at start, injected into SPA), Host/Origin allowlist, pin `fastapi>=0.132`, honour `ui_bind_host`. | P0 |
| B-H11 | `jobs.py:63-86,172-181` | Cancel only honoured by `sync` at batch boundaries; other kinds finish as `completed` with `cancelled=true`. | Cancellation token for every job kind (see spec 02). | P1 |

### Medium

| ID | Location | Defect | Fix |
|----|----------|--------|-----|
| B-M1 | `jobs.py:178-179` | `jobs.run_id` never set; `request_run_cancel` dead; cancel raises `CancelledError` inside `run_sync` skipping `finish_run`/staging cleanup; real shutdown cancellation swallowed. | Link run to job; cooperative cancel via token; distinguish shutdown. |
| B-M2 | `system_router.py:49`, `scheduler.py`, `run.py:214`, `project.py:478` | `init_schema()` on every health poll runs `_recover_stale_runs` → live run shown as `interrupted`. | Call once at startup; recover only at startup. |
| B-M3 | `store/db.py:157-165,725-760` | New connection per call, no WAL, 5 s busy timeout, whole-row read-modify-write in `update_job` can clobber a cancel flag. | WAL + `busy_timeout`, shared per-thread connection, column-wise UPDATEs. |
| B-M4 | `neo4j_store.py:257-259,274,320` | `MATCH (n {id:$id})` has no label → AllNodesScan; `neighborhood` `[*1..3]` explodes on hubs. | `MATCH (n:Entity {id:$id})`, cap traversal. |
| B-M5 | `neo4j_store.py:256-262`, `ExpandPayload` | `LIMIT` applied to one aggregated row; `edge_types` ignored; `max_hops` unbounded (0/neg → 500, 1000 → DoS). | Per-row LIMIT, honour edge types, clamp hops 1-6. |
| B-M6 | `neo4j_store.py:79-86` vs `197-209` | `n.pagerank` never written → overview orders alphabetically, not by rank. | Write `pagerank`, `degree`, `lod` as real properties. |
| B-M7 | `neo4j_store.py:39-145` | OFFSET pagination O(N²), autocommit per type per batch, stale delete deletes every node in DB (not only tas-sync's), null-generation never deleted, new driver per call (×2 per API call), no relationship index. | Keyset pagination, `execute_write`, scope delete to `:Entity`, cache one driver, rel index. |
| B-M8 | `vault/emit.py:60-73` | Swap deletes everything tool didn't generate (`.obsidian/`, user notes); Windows PermissionError when Obsidian has vault open (outside try). | Sync only managed subfolders; handle PermissionError. |
| B-M9 | `reparse.py:48-92` | `fetchall()` of every model JSON; 3 connections + commits per page; dead `diff_documents`; new snapshot even if unchanged; no progress/cancel. Snapshots/raw grow unbounded. | Stream with cursor, single transaction per batch, skip unchanged, retention policy. |
| B-M10 | `scheduler.py:97-110` | Cron state persisted before validation → invalid cron saved, app fails to start next boot. No misfire grace; dead `_run_sync_locked`. | Validate first; `misfire_grace_time`; remove dead code. |
| B-M11 | `config_persist.py`, `config.py` | `config_dir`/`data_dir` changes brick the dashboard; no range validation (`max_concurrency=0` deadlock, `success_threshold>1`); `None` can't clear a field. | Pydantic constraints; mark restart-required fields; allow null. |
| B-M12 | `sources_router.py:16`, `config.py:142`, `run.py:152`, `fetch/client.py`, `sdk/tracker.py` | Source-id regex excludes `-` and `.` (4 configured sources unmanageable) and `$` allows trailing `\n`; non-atomic `save_sources`; TOC re-fetch per 404; `Retry-After` ignored; GitHub 403 → empty digests saved as new state (all files "new" next run). | `fullmatch(r"[a-z0-9_.-]+")`, atomic write, honour `Retry-After`, don't persist on error. |
| B-M13 | `store/db.py:518-586`, `system_router.py:66-70` | FTS `MATCH` with raw user query → 500 on `"`/`:`; unbounded `limit`; `query_graph` binds ids twice (limit 500 → 1001 vars); unescaped `LIKE` on `props_json`. | Escape FTS query, clamp limits, temp table/CTE for ids. |
| B-M14 | `jobs.py:93-100` | `neo4j_auto_sync=True` makes `graph_rebuild` fail when Neo4j unconfigured; non-zero exit codes end as `completed`. | Auto-sync becomes a separate phase that is *skipped* with a warning; map exit≠0 → `failed`/`partial`. |
| B-M15 | `ontology/project.py:195-197` | Loop reassigns `parent_eid`; later params in the same table linked to wrong parent (`A`, `A.b`, `C` → `C` under `A`). | Use a local variable; add regression test. |
| B-M16 | `diff/engine.py:76-103` | `scopes`, `auth_context`, `data_format`, `response_bodies`, SDK members not diffed (spec promises semantic diff); `content_hash` over raw HTML flags markup-only changes. | Extend diff; hash normalized content. |
| B-M17 | `vault/emit.py`, `run.py:271`, `page.md.j2` | `".."` segment survives sanitize; colliding note names overwrite; `split()[0]` IndexError on empty title; unquoted YAML frontmatter values. | Strip dots, collision suffix, guard empty, YAML-quote. |
| B-M18 | `run.py` | No cross-process lock; cron container + CLI + dashboard share staging (`rmtree` at start). | Lock row/file with PID. |

### Low

- B-L1 `docker/Dockerfile`: supercronic unchecked/amd64-only, runs as root, no healthcheck.
- B-L2 `docker/crontab`: no log rotation, exit code discarded; cron = Sunday but scheduler default = Monday.
- B-L3 `docker-compose.yml`: Neo4j ports on all interfaces, `changeme` default password, tas-sync service lacks `TAS_NEO4J_*`.
- B-L4 `/api/ui-prefs/{key}` unbounded; `/api/system/health` leaks absolute paths and 200-char error strings.
- B-L5 deprecated `on_event`; `source/tas_sync.egg-info/` tracked despite `.gitignore`.
- B-L6 `AGENTS.md` refs wrong (`.docs/plan/`, `docs/lasks/lessons.md`).
- B-L7 `/api/runs/{id}/events` never terminates for unknown/zero-total/cancelled runs; `import asyncio` inside loop.
- B-L8 SSE: no heartbeat, event ids, replay; unbounded subscriber queues.
- B-L9 `limit` params on jobs/changes unbounded.

### Test gaps
Only 6 tests. Untested: `run_sync`, Store (jobs/runs/graph), job runner & cancel, vault swap, FetchClient retry, Neo4j store, projection (incl. B-M15), exports, config precedence, scheduler on a real loop. Existing `test_schedule_persisted` fakes `init_scheduler`; Cypher guard test covers one trivial case. See §D.

---

## B. Frontend

### High

| ID | Location | Defect | Fix |
|----|----------|--------|-----|
| F-H1 | `AppShell.tsx:83-87`, `jobs.py:157` | Backend returns HTTP 200 `{status:"busy"}`; UI toasts "Job queued" unconditionally; Overview ignores response. | Backend → 409 + active job; shared `useJobAction` hook handles 409 ("Already running — view"). |
| F-H2 | AppShell, Overview, Sources, Jobs, Schedule, Settings, Graph | No try/catch on mutations → unhandled rejections, no error feedback. Raw `Error: 503 /api/…: {json}` shown in pages. | Central `api()` error type (`ApiError` with parsed `detail`), `useMutation` + toast wrapper, per-page error boundaries. |
| F-H3 | `SchedulePage.tsx:20-49`, `scheduler.py:97` | `useEffect([data])` resets form on refetch/`next_run_time` change → unsaved edits lost; mode implicit; invalid cron persisted by backend. | `react-hook-form` + `zod` (already dependencies, unused); explicit mode toggle; dirty-state aware reset; server validation first. |
| F-H4 | `AppShell.tsx:72-75` | SSE only refreshes health; no `invalidateQueries` on job completion → Overview/Jobs/Changes/Sources stale; toast fires on every `job_*` incl. noisy `job_updated`; `job_failed` drops its `error`. | Central `useJobEvents` → store + query invalidation map. |
| F-H5 | `GraphExplorerPage.tsx:153` | `if (loading) return <Skeleton/>` unmounts the NVL canvas on every refresh (layout/zoom/selection lost; WebGL context churn, ~16 cap). | Keep canvas mounted; overlay progress. |
| F-H6 | `GraphExplorerPage.tsx:154-162` | Neo4j down/unconfigured → raw 503 JSON; no guidance. | Setup-state `EmptyState` with steps/actions (§ spec 03). |
| F-H7 | `GraphExplorerPage.tsx:78-86,222` | Detail fetch has no abort → race; `portal_url` read from payload that has no such column (button never appears); `neighbors` never shown; `[object Object]` property values; `?focus=` not highlighted/centred. | AbortController/React Query; backend join to `pages.portal_url`; render neighbours; JSON-aware value renderer. |
| F-H8 | `CypherPage.tsx` | `truncated` unused; `[object Object]`; columns from row 0; example buttons both "Example"; no loading/empty/Ctrl+Enter/history; errors as raw JSON in `<p>`; `text-red-600` token bypass. | Redesign per spec 03 §Cypher. |

### Medium

- F-M1 `SourcesPage`: no optimistic update/pending, doesn't refetch `source-stats`, Add/Delete missing though API supports them, Validate has no spinner and result only in toast; two calls where `/api/sources/stats` suffices.
- F-M2 Jobs page: no timestamps/duration/progress/status badge, cancel only for `running` (not `queued`), `progress.pages_done/total` unused.
- F-M3 Changes page: only run id/type/name; ignores `detail` & `portal_url`; no filter/search/pagination (hard 200 cap).
- F-M4 Ontology page: `style={{color}}` token bypass; edge types/properties not shown.
- F-M5 Overview: `Tile` misused (`description` holds the value); "Pages by API" silently truncated to 20; `runs` from API unused; no empty state.
- F-M6 Theme: `ThemeProvider` hard-codes `light-gray-medium`, class on wrapper not `<html>` → Radix portals render light once a switcher exists (latent bug); no switcher/persistence/`prefers-color-scheme`.
- F-M7 Fonts 404: weave CSS references `/fonts/*.woff2`, `web/public` missing, static dir ships none → falls back to Arial (and a prior commit chased an OTS font error).
- F-M8 No `<h1>`, `<main>`, skip link, `document.title`, favicon, 404 route, error boundary; graph canvas not keyboard accessible (no list alternative); status conveyed by text only.
- F-M9 React Query defaults (`retry:3`, `staleTime:0`, refetch on focus) cause noisy retries on 4xx/503; health endpoint runs `init_schema()` + `count(n)` per poll per tab (B-M2).
- F-M10 Dead deps: `recharts`, `react-hook-form`, `zod`, `lucide-react`, `@neo4j-nvl/interaction-handlers`. `tsconfig.app.json` `composite:true` with `noEmit:false`. `@adsk/weave-shadcn` is `file:../weave-shadcn` — sibling folder absent from this checkout, so a clean clone can't build.
- F-M11 Frontend tests: one placeholder (`smoke.test.ts`). `AGENTS.md` says tests live in `./tests`.
- F-M12 No reparse UI trigger though backend supports `kind: reparse` (spec feature unreachable).

### Low
Edge captions on all ~1200 edges clutter graph; node size ignores pagerank; no NVL zoom limits; `setParams({focus})` replaces other params and pushes history per click; Overview error uses `String(error)`.

---

## C. Cross-cutting UX/product gaps (detail in spec 03)
No first-run path; no visible product purpose (vault output location, last run result, change summary); jargon (LOD, Cypher, Ontology, "Push Neo4j"); flat 9-item nav; no icons; no breadcrumbs/page headers; no responsive layout; nothing advertises Ctrl+K.

## D. Test plan (acceptance for fixes)

Backend (`tests/`): precedence (env beats yaml); jobs: stale recovery, busy→409, cancel for each kind, worker survives DB-locked; `run_sync` failure → run finished, no swap on cancel/failed source; vault swap preserves `.obsidian`; projection param-parent regression; GraphML/Cypher export round-trip with real label/None props; Cypher guard corpus (bypass + false-positive cases) against `READ_ACCESS`; config path validation; scheduler invalid cron not persisted; FTS special chars; progress event ordering/throttling.
Frontend (`web/src/**/*.test.tsx`, Vitest + Testing Library + MSW): `useJobAction` (409/error/success), job event → invalidation map, toast rules, Schedule form dirty state, empty/error/loading state per page; axe-core checks in Playwright.
Visual (Playwright screenshots, light + dark, 375/768/1024/1440): see spec 03 §Validation.
