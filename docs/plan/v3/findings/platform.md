# Findings — Web API & platform

> Source: v3 audit, 2026-10-21, commit a7645a7 (branch feat/graph-update). Evidence gathered on sandbox copies of real data; file:line refer to that commit.
> **Stack:** FastAPI 0.142.2, Starlette 1.7.0, Pydantic 2.13.5, uvicorn 0.54.0, APScheduler 3.11.3, Python 3.13.7 (Windows 11).
> **Paths:** bare names are under `source/tas_sync/`:
> - `web/`: `security.py`, `app.py`, `jobs.py`, `progress.py`, `scheduler.py`, `event_bus.py`
> - `web/routers/`: `*_router.py`
> - `store/`: `db.py`, `migrate_runner.py`
> - `pipeline/`: `sync_service.py`
>
> `Dockerfile`, `docker-compose.yml` and `crontab` are in `docker/`. "doc 11" means `docs/plan/v2/11-target-architecture.md`; "14" means `docs/plan/v2/14-roadmap.md`.
>
> **Method:**
> - PoCs ran in-process (FastAPI `TestClient`) against a sandbox copy of the config, a sandbox vault, and a snapshot of the real DB (324 MB: 7,442 pages, 6,521 versions, 13 runs, 15 jobs).
> - Neo4j was pointed at a dead port.
> - Only the shutdown and SSE probes used a socket (uvicorn on :8794). Nothing touched :8765 or Neo4j.
> - **Sandbox incident:** a garbage-scope probe started a real full sync against the sandbox DB. It was killed after about 2 minutes, and what it did became evidence for PLAT-10 and PLAT-12.
>
> **Related:** `security.md` covers the same guard (SEC-1 ≈ PLAT-3, SEC-6 ≈ PLAT-2, SEC-2 overlaps PLAT-10). Fix them together.

## Summary

- **The API isn't secure by default.**
  - The README's LAN command (`serve --host 0.0.0.0`) exposes the whole API with no auth and no Host check. Auth is decided from the *configured* bind host, not the socket uvicorn actually binds (PLAT-1).
  - In the default loopback mode, Host/Origin checks are skipped, which opens DNS rebinding and CSRF (PLAT-3).
  - In Docker, a spoofed `Host: localhost` gets the token, while real LAN users get 403 (PLAT-2).
- **Config has two sources of truth.**
  - `.env` values, including `TAS_API_TOKEN`, are silently ignored, and UI saves of `.env`-backed fields return 200 but do nothing (PLAT-4).
  - Persisting `config_dir` makes `/api/config` and `/api/sources` return 500. A garbage `scope` became a **full 6,321-page sync** (PLAT-10).
- **The weekly schedule is unreliable.** The interval resets to now+7 d on every boot or save. Missed runs are dropped, a fire is silently skipped when a job is busy, and the cron preview repeats one timestamp 5× (PLAT-5).
- **The sync lock isn't exclusive.** In 5 of 5 race trials more than one process got it (up to 6 of 6). It relies on PIDs alone, which means nothing across containers, and only `sync` takes it (PLAT-6).
- **The API has no typed contract.** None of the 68 operations declares a response model. The committed `openapi.json` is missing 20 operations, so the CI drift check fails today. The "generated" TS types are written by hand (PLAT-7).
- **Job and run states disagree.** Cancelling a sync records the run as `failed`. Every non-zero exit, lock contention included, becomes job `partial` (PLAT-8).
- **Unattended runs leave no trace.** There is no logging framework. Real failed jobs #10 and #11 point to "job logs" that contain **0 rows**, and there is no alerting (PLAT-9).
- **Installs outside a git checkout are broken.** In Docker, `repo_root` resolves to `/usr/local/lib/python3.13`, so dashboard templates never reach the vault. Core won't import without `networkx` even with graph disabled (PLAT-11).

## Index

| ID | Severity | Title | Effort | Verified |
|---|---|---|---|---|
| PLAT-1 | Critical | `serve --host 0.0.0.0` exposes full API, no auth/Host check | S | ✓ |
| PLAT-2 | Critical | Docker/LAN: session endpoint gives token to spoofed `Host: localhost`; LAN users blocked | M | ✓ |
| PLAT-3 | High | Default mode: no Host/Origin protection → DNS rebinding + CSRF | S–M | ✓ |
| PLAT-4 | High | `.env` security knobs ignored; UI edits to `.env`-backed settings overridden | M | ✓ |
| PLAT-5 | High | Scheduler can't be trusted with weekly sync | M | ✓ |
| PLAT-6 | High | Sync lock not exclusive; covers only `sync` | M | ✓ |
| PLAT-7 | High | No typed API contract; stale OpenAPI; hand-written TS types | L | ✓ |
| PLAT-8 | High | Job/run state machine incoherent | M | ✓ |
| PLAT-9 | High | No logging, empty job logs, no alerting | M–L | ✓ (site count differs) |
| PLAT-10 | High | Settings/scope writes can brick app or become a full sync | M | ✓ |
| PLAT-11 | High | Packaging works only from a git checkout; core needs graph deps | M | ✓ |
| PLAT-12 | Medium | No graceful shutdown | M | — |
| PLAT-13 | Medium | Migrations non-transactional; can brick startup | S–M | — |
| PLAT-14 | Medium | Store overhead: connection per call, O(n) log append, 2 s health | M | — |
| PLAT-15 | Medium | Single worker, no queue | M | — |
| PLAT-16 | Medium | SSE ring fills with snapshots; IDs reset; legacy streams leak | S | — |
| PLAT-17 | Medium | CLI is a divergent, second-class entry point | M | — |
| PLAT-18 | Medium | Health mixes liveness and dependency probes; Docker healthcheck hammers CDN | S | — |
| PLAT-19 | Low | Legacy, duplicate, misplaced endpoints | S | — |
| PLAT-20 | Low | Inconsistent pagination/limits/caps; no versioning | S–M | — |
| PLAT-21 | Low | Token hygiene | S | — |
| PLAT-22 | Low | Settings UX gaps | S–M | — |
| PLAT-23 | Low | Graph coupling leaks into core endpoints | S | — |

## Critical and High

### PLAT-1 [Critical] `serve --host 0.0.0.0` exposes the full API to the network with no auth and no Host check
Verified ✓ (cli.py:155,161; app.py:48; security.py:33-38, 88-89; README.md:110-112)

**Evidence:**
- `cli.py:155,161` passes `--host` only to `uvicorn.run`.
- `app.py:47-48` builds the guard with `bind_host=_settings.ui_bind_host`.
- `security.py:33-38`: `auth_disabled()` reads `TAS_UI_BIND_HOST` or `settings.ui_bind_host` (default `127.0.0.1`), so it returns **True**.
- `security.py:88-89` then returns early, before any Host, Origin or token check.
- PoC (bind 0.0.0.0, no token):
  - `GET /api/config` with `Host: 10.20.30.40:8765` → **200**
  - `PUT /api/ui-prefs` → 200
  - `POST /api/jobs/{id}/cancel` → 202
  - `PUT /api/config {"ui_bind_host":"0.0.0.0"}` → 200
- README.md:110-112 recommends this exact command "for LAN testing".

**Impact:** anyone on the network can read config and paths, edit or delete vault files, change settings, and start or cancel jobs.

**Root cause:** auth is decided from configuration instead of the actual socket, and loopback is treated as "safe".

**Fix:**
1. Derive "loopback-only" from the effective bind. In `serve_cmd`, export `TAS_UI_BIND_HOST=<bind>` before `uvicorn.run`, or pass `create_app(bind_host=…)`.
2. Refuse a non-loopback bind when auth is off.
3. Always run the Host/Origin checks (see PLAT-3).
4. Fix README.md:110-112.

**Verify:** start the app with bind `0.0.0.0` and no token → startup error or 401. Host `10.x` → 403.

### PLAT-2 [Critical] Docker/LAN mode: `/api/system/session` hands the token to any client spoofing `Host: localhost`; legitimate LAN users are blocked
Verified ✓ (security.py:41-52, 97-98; system_router.py:45-51; docker-compose.yml:41,47,52; app.py:40-41). Compose sets `TAS_UI_BIND_HOST: 0.0.0.0`, so auth is **on** in Docker.

**Evidence:**
- `security.py:41-52`: the allowed hosts are only `{localhost,127.0.0.1,::1,<bind>}`.
- `security.py:97-98` exempts the session path from the token check, and `system_router.py:45-51` returns the token.
- `docker-compose.yml:41,47,52` binds `0.0.0.0` and publishes `8765:8765` on every host interface.
- PoC:
  - LAN Host `192.168.1.20:8765` → **403 Host not allowed**, so the dashboard is unusable remotely.
  - `GET /api/system/session` with `Host: localhost` → **200 and the token**.
  - Spoofed Host plus that token on `GET /api/config` → **200**.
  - `/openapi.json` → 200 with no token.
  - `?token=` is accepted on any endpoint.
- `app.py:40-41` prints the token to stdout, which ends up in the Docker logs.

**Impact:** anyone with `curl` gets full remote control of the container, including the vault volume and job triggers. Meanwhile browser users can't use the dashboard remotely.

**Root cause:** the Host header is used for authorization, and the bootstrap token is served without authentication.

**Fix:**
1. Serve the session endpoint only when `request.client.host` is loopback **and** the bind is loopback.
2. Add remote login: paste a token or passphrase to get an `HttpOnly; SameSite=Strict; Secure` cookie, and accept that cookie everywhere. `EventSource` sends cookies automatically, so `?token=` can go.
3. Make allowed hosts configurable (`TAS_ALLOWED_HOSTS`, or a trusted-proxy mode).
4. Guard `/docs` and `/openapi.json`, or disable them in prod.
5. Compare tokens with `secrets.compare_digest`.

**Verify:** a spoofed Host from a non-loopback client gets no token; the cookie login works; a listed LAN Host is allowed.

### PLAT-3 [High] Default local mode has no Host/Origin protection → DNS rebinding (full API) + simple-request CSRF of jobs
Verified ✓ (security.py:88-89 returns before `_host_ok` at :91 and `_origin_ok` at :94). Same defect as SEC-1.

**Evidence:** auth is disabled by default on loopback (`security.py:33-38`), so the guard returns at :88-89. PoC in default mode:
- `GET /api/config` with `Host: evil.example` → **200**.
- Cross-origin `PUT /api/ui-prefs` → 200.
- `PUT /api/config {"ui_bind_host":"0.0.0.0"}` → **200, persisted to YAML**.
- Form-encoded `POST /api/runs` with `Origin: http://evil.example` reached the handler. It got 409 only because a busy job was pre-seeded; otherwise it would have started a full sync.
- `GET /api/export/graphml`, the kind of request an `<img>` tag makes, reached the handler.
- `POST /api/jobs/{id}/cancel` → **202**.

**Impact:**
- Any web page the user visits can start or cancel 30-minute syncs and graph jobs.
- A DNS-rebinding page gets same-origin read/write on the vault, config and sources.
- It can also set `ui_bind_host` to 0.0.0.0, which turns into PLAT-1/2 on the next restart.

**Root cause:** turning auth off also turns off the anti-rebinding and anti-CSRF checks.

**Fix:**
1. Run `_host_ok` and `_origin_ok` unconditionally, and limit `TAS_DISABLE_API_AUTH` to the token check.
2. Require `Content-Type: application/json` or a custom header such as `X-TAS-Request: 1` on every mutating route.
3. Replace `GET /api/export/{fmt}` with `POST /api/jobs` plus an artifact GET.
4. Remove `POST /api/runs`.

**Verify:** with auth off, Host `evil.example` → 403, and a form POST to `/api/runs` → 403 or 415.

### PLAT-4 [High] `.env` security knobs are silently ignored, and UI edits to `.env`-backed settings are silently overridden
Verified ✓ (config.py:59; security.py:17,28,31,33; features.py:19,29; path_safety.py:79; config_persist.py:114-120; no `load_dotenv` anywhere in the code). Line-number note: the cited `config.py:31` read of `TAS_CONFIG_DIR` is at line 32 today. The local `.env` does define `TAS_API_TOKEN`, `TAS_DISABLE_API_AUTH` and `TAS_MAX_CONCURRENCY` (only the key names were checked).

**Evidence:**
- `config.py:59` gives `.env` to pydantic-settings but never exports it to `os.environ`.
- These read **only** `os.environ`: `security.py:17,28,31,33`, `features.py:19,29`, `config.py:31` (`TAS_CONFIG_DIR`) and `path_safety.py:79`.
- So `TAS_API_TOKEN` and `TAS_DISABLE_API_AUTH=1` in `.env` have no effect. PoC with auth forced on: `api_token() == <.env token>` → **False**, because a random token was generated instead.
- `config_persist.py:115-120` also checks only `os.environ` to decide whether a field is locked. PoC: `PUT /api/config {"max_concurrency":3}` → **200** and the YAML was updated, but the **effective value stayed 8** (from `.env`), and the schema had no `x-tas-locked-by-env`.
- Line 31 of the user's `.env` is prose without a leading `#`, so every command prints `python-dotenv could not parse statement starting at line 31`.
- Two docs are wrong for the default mode: SPEC.md:63 ("auto-generated if unset") and README.md:99 ("console prints an API token").

**Impact:** users think they've turned auth on when they haven't. Saves report success but change nothing.

**Root cause:** ad-hoc `os.environ` lookups bypass the Settings model.

**Fix:**
1. Move `api_token` (`SecretStr`), `disable_api_auth`, `allow_dev_origin`, `disable_path_checks`, the feature flags and `config_dir` into `Settings`, and read them only through `get_settings()`.
2. Derive "locked" from the pydantic source that supplied each value, and return `{value, source: default|yaml|dotenv|env}` per field.
3. Have `doctor` lint `.env` for unparsable lines and unknown `TAS_*` keys.

**Verify:** a token set in `.env` is honoured; `.env`-sourced fields are marked locked in the schema and API, and are disabled in the UI.

### PLAT-5 [High] The scheduler can't be trusted with the product's core promise (weekly sync)
Verified ✓ (scheduler.py:24-27, 63-64, 67-71, 96-103, 112-121; schedule_router.py:19-24; docker/crontab). Note: `misfire_grace_time=1` and `coalesce=True` come from APScheduler's defaults; `scheduler.py:80` sets no `job_defaults`.

**Evidence** (scheduler PoC):
- **(a) The interval resets on every start and save.** Two boots 14 s apart gave a `next_run_time` of 2026-10-28T18:20:**19** and then 18:20:**33**.
  - `scheduler.py:96-103` calls `remove_all_jobs()`, then re-adds `IntervalTrigger(minutes=10080)`, which starts counting from now.
  - Interval is the default mode (`scheduler.py:24-27`).
  - Every `PUT /api/schedule` resets it as well.
- **(b) Missed runs are dropped.** With `misfire_grace_time: 1` and `coalesce: True`, there is no catch-up after sleep, power-off or a long event-loop stall.
- **(c) A busy worker means a silent skip.** `_enqueue_sync_job` (`scheduler.py:63-64`) ignores the `{"status":"busy"}` result: no log, no retry.
- **(d) The cron preview is still broken.** `preview_schedule(cron="0 3 * * 1")` returns `['2026-10-27T03:00:00-04:00' ×5]`, a single distinct value. The cause is `get_next_fire_time(prev, now)` with a constant `now` (`scheduler.py:112-121`). R0 claimed this was fixed.
- **(e) No validation, no timezone.**
  - `PUT /api/schedule {"mode":"banana"}` → 200 (`schedule_router.py:19-24`).
  - Cron runs in server local time: America/New_York on this machine, UTC in Docker.
  - The defaults disagree: the Docker crontab runs Sunday 03:00 UTC, the app Monday 03:00 local.
- **(f) No visibility.** There is no last-run record, no "overdue" state and no notification. Scoped schedules (doc 11 §9) are missing, and `_run_sync_locked` (`scheduler.py:67-71`) is dead code.

**Impact:** on a laptop or dev box restarted at least weekly, the weekly sync may **never** run, or run erratically, and nothing signals it.

**Root cause:** the job is re-added statelessly on boot, with APScheduler defaults left unchanged.

**Fix:**
1. Persist `last_fired_at` and `last_result` in `app_state`.
2. On boot, compute the next fire from `last_fired_at` (interval) or from the trigger (cron). If a run was missed, enqueue one catch-up (`misfire_grace_time=None`, `coalesce=True`).
3. Reapply the schedule only when it actually changes.
4. When the worker is busy, queue the run (PLAT-15) or retry with backoff, and record "skipped: busy".
5. Fix the preview by setting `now = nxt + 1µs` after each result.
6. Make `mode` a `Literal["interval","cron"]` and add a `timezone` field (default local, shown in the UI). Allow multiple named schedules, each with a `scope`.
7. Swap `SQLAlchemyJobStore` for `MemoryJobStore`. State already lives in `app_state`, so this drops the SQLAlchemy dependency and job pickling.
8. Optional: `tas-sync schedule install` registers an OS scheduler entry (Task Scheduler, launchd or a systemd timer).

**Verify:** freezegun tests cover restart persistence, overdue catch-up, busy → queued, 5 distinct cron previews, and `mode` → 422.

### PLAT-6 [High] The cross-process sync lock is not exclusive (race + PID-only liveness) and covers only `sync`
Verified ✓ (sync_lock.py:43-58 reads then upserts with no transaction; liveness is `os.kill(pid,0)` at :33-40/:49 and `host` is never compared; the only callers are sync_service.py:73 and :377; db.py:249-257)

**Evidence:**
- **Race.** `sync_lock.py:43-58` reads and then upserts with no transaction. A PoC with 6 processes behind a barrier gave **3, 6, 6, 6, 6 of 6 holders**: more than one holder in all 5 trials.
- **PID-only liveness.** `sync_lock.py:47-51` checks `os.kill(pid,0)` and never compares `host`. Docker's cron and dashboard containers have separate PID namespaces, so the lock is either stolen or stuck until `STALE_HOURS=6`. There is no heartbeat or lease.
- **Narrow coverage.** Only `SyncService.run` takes the lock. These also write but don't take it, contrary to doc 11 §5 ("held for all vault-writing kinds"):
  - `reparse` (`pipeline/reparse.py:108`)
  - `migrate v2`
  - the vault CRUD API
  - `vault watch`
- **Startup recovery is too broad.** `db.py:249-257`: `recover_on_startup` marks **every** `running` run as `interrupted`, including one that a separate CLI or cron process is still executing.
- **Two schedulers.** Docker runs supercronic weekly (`docker/crontab`), and the in-app scheduler can be enabled too, with no warning.
- Not a bug: `os.kill(pid,0)` behaved correctly on Windows in same-console, cross-console and no-console tests.

**Impact:** concurrent syncs share one staging dir (wiped at `sync_service.py:78-81`), one vault and one DB. That means lost writes, `UNIQUE` collisions (the same class of failure as real jobs #10/#11) and a corrupted change history.

**Root cause:** the lock is a plain key-value write.

**Fix:**
1. Acquire atomically, then check `changes() == 1`:
   ```sql
   BEGIN IMMEDIATE;
   INSERT INTO app_state(key, value_json, updated_at) VALUES ('sync_lock', ?, ?)
   ON CONFLICT(key) DO UPDATE SET …
   WHERE json_extract(value_json, '$.expires_at') < now OR owner = me;
   ```
2. Use a lease with `expires_at`, renewed by a 30 s heartbeat from the running job.
3. Compare `host`/`boot_id` before trusting the PID.
4. Take the lock for every kind that writes the vault or versions.
5. On startup, recover only runs whose lease has expired.
6. Use one scheduler in Docker: preferably in-app (drop supercronic), or have cron call the dashboard API.

**Verify:** the race test as a pytest asserting exactly one holder, plus a cross-host lease test.

### PLAT-7 [High] No typed API contract: 0/68 response models, stale OpenAPI artifact, hand-written "generated" TS types
Verified ✓. The only `response_model` in the source is `=None` (system_router.py:138). `web/scripts/export-openapi.py:11-14` imports `app` without running the lifespan. The committed `web/openapi.json` has 48 operations. `web/src/api/generated/models.ts:1` reads "Hand-maintained". `ci.yml:39-43` runs `git diff --exit-code openapi.json`.

**Evidence:**
- **Every operation returns untyped JSON** (see the route inventory).
- **OpenAPI drift.**

  | Source | Ops | Why |
  |---|---|---|
  | Live app | 68 | |
  | Export, as CI runs it | 56 | the export skips the lifespan, so the 12 plugin ops are never registered |
  | Committed file | 48 | 8 vault ops behind the export, so `ci.yml:39-43` **fails on the current tree** |

  The `/api/vault/tree` params have drifted too.
- **Error bodies come in 5+ shapes:**
  - `{"detail":"str"}`
  - `{"detail":{"error":"job_active","job":…}}` (409)
  - FastAPI 422 lists
  - middleware `{"detail":"Host not allowed"}`
  - `text/plain "Internal Server Error"` (500)

  Only jobs use `{code,message,hint,retryable}`.
- **Enums are free strings.**
  - The real DB stores severity as both `add` (6,291 legacy rows) and `additive` (1,151), so filtering on `additive` misses 85% of rows.
  - `change_type` is `page` for all 7,442 rows.
  - The API can't advertise valid values.
- **OperationIds are auto-generated**, e.g. `api_get_config_api_config_get`.
- This violates doc 11 §1.6/§8 and lesson 2026-10-14 ("never return untyped dicts across the API seam").

**Impact:** contract drift, the class of bug that shipped P0–P5 broken, goes unnoticed. Frontend types can lie, and external integrations (CLI-over-API, MCP, extensions) have nothing stable to build on.

**Fix:**
1. Add Pydantic response models for every route, starting with jobs, runs, changes, schedule, config, sources and vault. Use `Literal`/`Enum` for statuses, severities, categories and kinds.
2. Add one global exception handler that emits `{"error":{"code","message","hint","details"}}` with a request id. It should cover HTTPException, validation errors and unhandled 500s.
3. Make the export run the lifespan, or call `register_graph_plugin(app)` with all features on.
4. Generate the TS types with `openapi-typescript` into `api/generated/`, and fail CI on any diff.
5. Set explicit `operation_id`s and mount `/api/v1` before external consumers exist.

**Verify:** CI regenerates `openapi.json` and the TS types with zero diff, and a contract test asserts that no route lacks a `response_model`.

### PLAT-8 [High] Job/run state machine is incoherent (cancel ⇒ run `failed`; every non-zero exit ⇒ job `partial`)
Verified ✓ (progress.py:12 declares `class JobCancelled(Exception)`; sync_service.py:340-357 catches it in `except Exception` and finishes the run `failed`; jobs.py:161-174; sync_service.py:73-76)

**Evidence:**
- **Cancel ⇒ failed run.** PoC: a real `SyncService` using the repo's `aps_mock_transport` was cancelled during fetch. The job ended `cancelled`, but the **run row has `status='failed'`, `errors:[""]`, `cancelled:false`**. `JobCancelled` subclasses `Exception` (`progress.py:12`), so the `except Exception` at `sync_service.py:340-357` catches it.
- **Any non-zero exit ⇒ job `partial`.** `jobs.py:161-174` maps every non-zero `run_sync` exit to "Job finished with errors":

  | Outcome | Run | Job |
  |---|---|---|
  | Discovery failure | `failed` | `partial` |
  | Lock contention (`return 2`, `sync_service.py:73-76`) | **no row** | `partial` |
  | Below success threshold | `partial` | `partial` |
  | Pages failed, ratio ≥ threshold | `partial` | `completed` |

- **Two vocabularies:** job `completed` vs run `success`.
- **Three cancel channels:**
  - a `threading.Event` (`jobs.py:75`)
  - `jobs.cancelled` (`db.py:1262`)
  - `run_progress.cancelled` (`db.py:1078`, polled once per batch at `sync_service.py:141`)
- **Two progress writers.** The `_progress` callback writes `{done,total,unit,pct,message}` on every batch (`jobs.py:95-106`), and `ProgressReporter` writes `{…,eta_s,phase_key}` (`progress.py:124-133`). The stored payload alternates shape. The single progress writer from doc 11 §9 was never built.

**Impact:** run history and Overview health report cancels as failures. Users can't tell "already running" from "partially failed", and the ETA flickers.

**Fix:**
1. Make `JobCancelled` a `BaseException`, or re-raise it before the generic handler, and have `SyncService` finish the run as `cancelled`.
2. Return a typed `RunOutcome(status, run_id, reason)` instead of exit codes, and map it 1:1 to the job. A busy lock should be rejected at enqueue time: `rejected`/409.
3. Use one status enum for both jobs and runs, exported via OpenAPI.
4. Keep one cancel token: the Event, plus the DB flag only for cross-process cancels.
5. Delete the `_progress` callback and `run_progress`.

**Verify:** a table-driven test that checks every outcome → (run.status, job.status, event).

### PLAT-9 [High] Unattended operation is opaque: no logging, empty job logs, no alerting
Verified ✓ (only identity/page_id.py imports `logging`; sync_service.py:207,305 are the only `reporter.log` calls; jobs.py:177-179, 212-213). ⚠ The site count differs: the current tree has **30** `console.print` sites under `source/tas_sync`, not 40. The conclusion stands.

**Evidence:**
- Only `identity/page_id.py` imports `logging`. Everything else uses rich `console.print` (cited as 40 sites). There is no log file, rotation, level config or request ID.
- Sync calls `reporter.log` at just 2 sites (`sync_service.py:207,305`).
- Real failed jobs **#10 and #11** (2026-10-16) failed with "UNIQUE constraint failed: page_registry.page_key" and the hint **"See job logs for details"**, yet they have **0 `job_logs` rows**. The 14-day retention hasn't run out yet, so it isn't the cause.
- Errors are stored as `str(exc)[:500]` with no traceback (`jobs.py:177-179`).
- The worker loop silently swallows every exception (`jobs.py:212-213`).
- Nothing sends a notification on failure or breaking changes.
- Health reports no last successful sync and no data age.
- Docker cron appends to `/data/cron.log` forever (`docker/crontab`).

**Impact:** a weekly unattended job can fail for weeks unnoticed, and when someone does look, nothing explains why.

**Fix:**
1. Use stdlib `logging` with a JSON/console formatter and a rotating file in `data/logs/`.
2. Add a handler that mirrors WARNING+ and per-page fetch/parse failures into `job_logs`, and put the traceback in `error.details`.
3. Add a `notify` module: a generic webhook with a Teams/Slack payload, optional SMTP. Events: `run.failed`, `run.partial`, `changes.breaking`, `schedule.overdue`.
4. Add `last_success_at` and `stale` (more than 1.5× the schedule period) to health, and show a banner when stale.
5. Add a `/api/system/diagnostics` zip with redacted config, versions and the last N logs.

**Verify:** an induced failure produces log lines, a traceback, a webhook call (mocked), and page-level errors in `job_logs`.

### PLAT-10 [High] Settings and scope writes can brick the app, persist invalid values, or silently turn into a full sync
Verified ✓:
- `config.py:29-38` reads only `TAS_CONFIG_DIR` or the default YAML.
- `config_persist.py:71-87` saves to `resolved_config_dir()`.
- `config_dir` is in `PERSIST_FIELDS` (config_persist.py:27).
- `config_router.py:21-40` has no bounds on `max_concurrency`, `requests_per_second`, `max_retries` or `success_threshold`.
- sync_service.py:136,140 sets `batch_size = max_concurrency*4`.
- config_persist.py:87 is a plain `write_text`.

**Evidence:**
- **(a) Split brain.** `PUT /api/config {"config_dir": X}` → 200.
  - Afterwards `GET /api/config` and `GET /api/sources` both return **500** (`FileNotFoundError …\newcfg\sources.yaml`).
  - Later saves go to `X/settings.yaml`, which nothing reads. The effective `job_log_retention_days` stayed 14, and there are now two `settings.yaml` files.
  - The cause: `YamlSettingsSource` reads `TAS_CONFIG_DIR` or the repo config (`config.py:27-38`), while saves follow `resolved_config_dir()` (`config_persist.py:71-87`).
- **(b) No constraints.** `PUT {"max_concurrency":0,"requests_per_second":-1,"success_threshold":7,"max_retries":-3}` → 200, and the values were persisted (`config_router.py:21-40`, `config.py:62-66`).
  - `max_concurrency=0` gives `batch_size=0`, so `range(0, n, 0)` raises `ValueError` (`sync_service.py:136,140`).
  - `success_threshold=7` means the vault is never applied.
  - `user_agent:""` is accepted.
- **(c) No restart-required flags.** The schema's only x- keys are `x-tas-group`, `x-tas-locked-by-env` and `x-tas-secret`, yet `ui_bind_host`, `feature_*` and the paths need a restart. Feature toggles are half-live: job kinds change immediately (`features.py`), routes only after a restart (`plugin.py:7-18`).
- **(d) Non-atomic writes.** `config_persist.py:87` and `config.py:146-150` use a plain `path.write_text`. A crash mid-write can empty `sources.yaml`, after which every endpoint returns 500.
- **(e) Garbage scope accepted.**
  - `POST /api/sources {"scope":{"kind":42,"include":"nope"}}` → 200.
  - `POST /api/jobs {"kind":"sync","params":{"scope":{"kind":42}}}` was accepted and **ran a full 26-source sync ("Discovered 6321 pages")**.
  - The junk source then failed discovery (TOC 403), which blocks the vault apply for everyone.

**Impact:** a single bad save can take the API down, stop syncs from applying, or start an unrequested full sync.

**Fix:**
1. Remove `config_dir` from `PERSIST_FIELDS`, so it can only come from env or the CLI.
2. Add bounds such as `Field(ge=1, le=64)` to `Settings`, and validate the merged result before writing.
3. Write atomically: temp file + `os.replace`, keeping a `.bak`.
4. Return `restart_required` in the PUT response and the schema.
5. Type `JobCreate` as a discriminated union per kind (`SyncParams{scope: SourceScopeModel}` …). Reject an unknown scope with 422; never fall back to "whole".
6. Validate a new source's TOC before persisting it.

**Verify:** each bad payload → 422, and a crash-injection test where the config survives.

### PLAT-11 [High] Packaging and config resolution only work from a git checkout; core can't run without graph deps
Verified ✓:
- `config.py:13-18` falls back to `here.parents[2]`.
- The Dockerfile runs `pip install .` from `/app`.
- `sync_service.py:248-252` copies from `settings.repo_root/"vault-templates"`, and `_copy_dashboards` returns silently when that path is missing (`sync_service.py:40-42`).
- `pyproject.toml:43-44` package-data omits templates and `sources.yaml`.
- Graph modules are imported at module level in `jobs.py:9-10`, `config_router.py:15`, `system_router.py:11` and `cli.py:11-12`.
- `neo4j`, `numpy`, `networkx` and `rdflib` are core `dependencies` (`pyproject.toml:14-20`) as well as being in the `graph` extra.

**Evidence:**
- **`repo_root` is wrong outside a checkout.** `config.py:13-18` walks up to a `pyproject.toml`, falling back to `parents[2]`. In the Docker image (`pip install .`, `Dockerfile:42-58`), `config.py` sits in `/usr/local/lib/python3.13/site-packages/tas_sync/`, and `/app/pyproject.toml` isn't an ancestor. So `repo_root=/usr/local/lib/python3.13` (computed).
- **Docker vaults never get dashboards.** `sync_service.py:248-252` looks in `/usr/local/lib/python3.13/vault-templates`, which doesn't exist, and `_copy_dashboards` returns silently. The vault gets **neither `_Dashboards/Overview|Coverage|Recent Changes` nor the `_Meta/Run Log` template**, only empty folders (`emit.py:163-167`), even though the Dockerfile copies `/app/vault-templates`.
- **pip/pipx installs land in the wrong place.** Default data, config and vault dirs end up under the interpreter's lib dir. `config/sources.yaml` and `vault-templates/` aren't package data (`pyproject.toml [tool.setuptools.package-data]`), and `.env` is looked up beside site-packages.
- **Core can't import without graph deps.** With `TAS_FEATURE_GRAPH=0` and `neo4j/rdflib/networkx/numpy` blocked, `import tas_sync.cli` and `import tas_sync.web.app` fail with "missing … networkx". The imports come from `jobs.py:9-10`, `config_router.py:15`, `system_router.py:11` and `cli.py:11-12`. The R8 exit criterion ("core installs and runs with features.graph=false and no graph deps") is unmet.

**Impact:** Docker deployments silently lose vault features, `pipx install tas-sync` is unusable, and the promised lean install doesn't exist.

**Fix:**
1. Use `platformdirs` for default dirs (e.g. `%APPDATA%\tas-sync`, `~/.local/share/tas-sync`), with `TAS_HOME` as an override.
2. Ship `sources.yaml` and `vault-templates/` as package data, read via `importlib.resources`, and have `tas-sync init` copy them out.
3. Use `repo_root` only in dev.
4. Import graph code lazily inside the job and router handlers, and keep the graph deps only in the `[graph]` extra.
5. Add a CI job that installs the wheel without extras and runs smoke tests.

**Verify:** `pip install dist/*.whl` in a clean venv, then `tas-sync init && tas-sync serve` succeeds. A Docker test asserts `_Dashboards/Overview.md` exists after a sync.

## Medium

### PLAT-12 [Medium] No graceful shutdown: stop waits for (or kills) the in-flight job, with no cancel and no cleanup
- **Evidence:**
  - The lifespan has nothing after `yield` (`app.py:28-42`): no scheduler shutdown, no cancel tokens, no worker cancel.
  - PoC (uvicorn :8794, a 25 s stub job): shutdown was requested at t+7.5 s, but the server only stopped at **t+30.4 s**, after the job ran to completion (`asyncio.run` joins the executor).
  - `docker stop` (10 s grace) SIGKILLs a 30-minute sync mid-write. After such a kill in the sandbox, run #14 stayed `running` and `sync_lock` stayed held by dead PID 57180 until the next start.
- **Fix:**
  - On shutdown: set every cancel token, wait up to N s (configurable), finish the run as `interrupted` with a resumable marker, release the lock, and call `scheduler.shutdown(wait=False)`.
  - Add `stop_grace_period: 60s` to compose.
  - Journal the vault apply so the next start can finish or roll back.
- **Verify:** start a job, then shut down. The job and run end `cancelled` or `interrupted` within the grace period, and the lock is released.

### PLAT-13 [Medium] Migrations are non-transactional, implicit, and can brick startup
- **Evidence:**
  - **Non-atomic migrations.** `migrate_runner.py:34-41` runs `executescript`, which auto-commits, and only then records the version in `schema_migrations`. Repro: deleting the v4 bookkeeping row made the next `init_schema()` fail with **`duplicate column name: kind`**, so the app could not start.
  - **Ad-hoc ALTERs** also run outside the runner (`db.py:210-220`, `migrate_runner.py:46-50`).
  - **`init_schema()` runs from 6 call sites,** including once **per request** through `scheduler._store()` (`scheduler.py:30-34`), so `GET /api/schedule` and `/api/system/health` both pay for it.
  - **No safety net:** no pre-migration backup, no downgrade guard, no `PRAGMA user_version`.
- **Fix:**
  - Wrap each migration in `BEGIN; …; INSERT schema_migrations; COMMIT`, running statements one at a time with `conn.execute`.
  - Route every ALTER through the runner, and make each one idempotent.
  - Migrate once at process start (`tas-sync db migrate`, which `serve` calls). Before any pending migration, back up the DB with the SQLite backup API.
  - Refuse to start if the DB version is newer than the code.
- **Verify:**
  - Crash injection between statements, then a restart that succeeds.
  - A version-guard test.

### PLAT-14 [Medium] Store layer overhead: connection per call + `synchronous=FULL`, an O(n) log append, and a 2 s health check
- **Evidence:**
  - **Connection per call.** Every method opens a new connection (`db.py:190-199`). Measured:

    | Operation | Time |
    |---|---|
    | Open + read | **8.2 ms** |
    | Open + write + commit | **13.1 ms** |
    | Reused connection with `synchronous=NORMAL` | **0.10 ms** (about 100× faster) |

  - **Log append degrades with table size.** `append_job_log` (`db.py:1202-1221`) runs a `NOT IN (… LIMIT 5000)` delete plus a global `DELETE … WHERE ts < datetime('now','-14 days')` on every append, which is a `SCAN job_logs` with no index on `ts`.
    - The median append takes 14.6, 22.5, 67.5 and 123 ms at 0, 20k, 100k and 300k rows.
    - With per-page logging (PLAT-9), that adds up to about 13 min per sync.
    - The cutoff is a hardcoded 14 days that ignores `job_log_retention_days`.
    - It compares timestamps written with a `T` against ones written with a space, which can be off by up to a day.
  - **Slow health check.** `/api/system/health` has a median of **2.08 s** when `feature_neo4j` is on and Neo4j is down. The UI polls it every 15 s per tab (`AppShell.tsx:96-97`, `OverviewPage.tsx:82-83`).
  - **Everything else is fine.** Other endpoints take 3–73 ms warm. Cold: `/api/dashboard` 351 ms, `/api/sources/stats` 327 ms.
- **Fix:**
  - Use a per-thread connection cache, setting `synchronous=NORMAL; foreign_keys=ON; temp_store=MEMORY` once.
  - Batch log inserts, prune once at job end or startup, index `job_logs(ts)`, and use `job_log_retention_days`.
  - Cache Neo4j health for 30–60 s, with `connection_timeout=2`.
  - Materialize source stats at the end of each run.
- **Verify:**
  - A CI benchmark with a budget per endpoint.
  - Append p95 < 2 ms at 300k rows.

### PLAT-15 [Medium] A single worker with no queue: everything is 409, schedules are lost, nothing can chain
- **Evidence:**
  - **One job at a time.** `jobs.py:232-243` rejects any job while another is active, so a 30-minute sync blocks even a read-only export.
  - **No chaining.** Scheduled runs are lost (PLAT-5c), and the only chain is the `graph_rebuild_after_run` flag.
  - **Polling.** The worker polls the DB every 0.5 s (`jobs.py:204-214`).
  - **Missing from doc 11 §9:** the `render {scope}` job kind and scoped schedules.
- **Fix:**
  - Add a DB-backed FIFO queue (the `queued` status already exists) with per-kind resource locks: `vault-writer` is exclusive, `read-only` is shared.
  - Make `POST /api/jobs` take `queue: true` (the default) and return the queue position; return 409 only for exact duplicates.
  - Add `depends_on` for chains.
  - Wake the worker with an `asyncio.Event` instead of polling.
- **Verify:**
  - An export runs or blocks during a sync according to the resource rules.
  - A schedule that fires mid-sync is queued.
  - Chained jobs run in order.

### PLAT-16 [Medium] SSE: the replay ring fills with per-connection snapshots; IDs reset on restart; legacy streams leak
- **Evidence:**
  - **Snapshots in the replay ring.** `snapshot_sse()` calls `_assign_id()` (`event_bus.py:50-53`), which appends to the replay ring (`event_bus.py:39-43`). PoC: 2 connects plus 1 event left `[snapshot, snapshot, job_completed]` in the ring; 20 connects added 20 entries. Doc 11 §9 says snapshots must not enter the ring. Effects:
    - reconnecting clients replay other tabs' stale snapshots
    - after about 500 page loads, snapshots evict the real events
  - **IDs restart at 1 on every server restart** (`event_bus.py:36`). Old `Last-Event-ID`s then replay nothing, and IDs go backwards.
  - **Legacy streams.** `GET /api/runs/{id}/events` (`app.py:62-85`) never ends for failed or cancelled runs, and polls the DB every 1 s. `GET /api/jobs/{id}/events` (`jobs_router.py:80-99`) polls too. The frontend uses neither.
- **Fix:**
  - Build snapshots without `_assign_id`, so they carry no `id:`.
  - Make IDs `"<boot>:<n>"`, and send a fresh snapshot when the boot epoch doesn't match.
  - Delete both legacy streams.
- **Verify:**
  - The ring holds no snapshots.
  - A reconnect with an old-epoch ID gets a snapshot.

### PLAT-17 [Medium] The CLI is a divergent, second-class entry point
- **Evidence (`cli.py`):**
  - **It bypasses the job system.** `run`, `reparse` and `graph *` run in-process, so they never appear in the Job Tray and can't be cancelled from the UI. A run shows `running` with no job attached.
  - **Missing commands and flags:** `--scope`/`--url` (URL resolution is API-only, in `targets_router.py`), `status`, `jobs`, `changes`, `digest`, `sources add <url>`, `config get/set/validate`, `init`, `backup/restore`, `db migrate/vacuum`, `logs`, `--version`, `--json`.
  - **Wrong exit codes.** `discover` exits 0 even with TOC failures (`cli.py:32-54`), `graph push-neo4j` always exits 0 (`cli.py:115-122`), and `run`'s 0/1/2 codes are undocumented.
  - **Rich bars in the server.** `rich.Progress` bars render inside the server process during dashboard jobs (`sync_service.py:138`).
  - **Cosmetic only:** `—`/`→` print as `�` on cp1252 pipes.
- **Fix:**
  - Add a client mode: if a server is running (detected via lockfile or port), `tas-sync run …` posts to `/api/jobs` and tails the SSE stream. `--local` forces in-process execution.
  - Add the missing commands and `--json` output.
  - Document the exit codes: 0 ok, 1 partial, 2 busy, 3 config error, 4 failed.
  - Disable rich live output when stdout isn't a TTY or the job runs under the worker.
- **Verify:**
  - Typer `CliRunner` tests for every command and exit code.
  - A job submitted from the CLI shows up in `/api/jobs`.

### PLAT-18 [Medium] Health/readiness design mixes liveness with dependency probes; the Docker healthcheck hammers the CDN
- **Evidence:**
  - **`/api/system/health` checks too little** (`system_router.py:54-83`). `database.ok` only checks that the file exists, and Neo4j is probed inline. It doesn't check vault writability, disk space, the bundle, the last successful sync or the schema version.
  - **The Docker healthcheck is expensive.** `Dockerfile:74-75` runs `tas-sync doctor` every 60 s in **both** containers.
    - Each run makes 26 TOC GETs at 2 rps (`run.py:47-68`), so it takes 13 s or more against a 30 s timeout.
    - That's about **37k CDN requests per day per container**.
    - It flaps when the CDN is slow, yet never checks the HTTP server.
- **Fix:**
  - Add `GET /api/healthz`: process + `SELECT 1`, under 10 ms, unauthenticated, returns no data.
  - Add `GET /api/readyz`: migrations, vault writable, scheduler running.
  - Keep `/api/system/health` as the rich status, and cache it.
  - Docker: `curl -fs localhost:8765/api/healthz` for the dashboard, and a heartbeat file for cron.
  - Run `doctor` only on demand.
- **Verify:**
  - The healthcheck stays green with no network.
  - healthz p99 < 20 ms.

## Low

| ID | Title | Fix |
|---|---|---|
| PLAT-19 | **Legacy, duplicate and misplaced endpoints.** Doc 11 §8 lists `POST /api/runs` (`system_router.py:109-122`), `GET /api/changes/legacy` (`changes_router.py:42-48`) and `GET /api/export/{fmt}` (`system_router.py:138-166`) for removal; all are still live. The export also keeps serving a stale cached file after rebuilds. `/api/changes/runs` duplicates `/api/runs`, `/api/favicon.ico` sits under `/api`, and `/api/dashboard` overlaps health and stats. `/api/artifacts/{job_id}` was never built. | Delete them. Add `POST /api/jobs {kind:"export"}` and `GET /api/jobs/{id}/artifact`. |
| PLAT-20 | **Inconsistent pagination and limits; no versioning.** `/api/runs?limit=100000000` → 200 with no cap (`system_router.py:103-106`, `db.py:716`), while `/api/jobs` is capped at 100 with no offset. Response shapes differ: `{items,total,limit,offset}`, `{…,next_offset}`, `{q,items,count}` and bare lists. `/api/ui-prefs/{key}` accepts any key and a 2 MB value. There's no body-size limit and no `/api/v1`, and the OpenAPI `version` is still `0.1.0`. | Use one `Page[T]` (`items,total,limit,offset,next_offset`) and cap every limit. Whitelist ui-pref keys and cap their size. Add body-size middleware. Mount `/api/v1`, and take the version from the package. |
| PLAT-21 | **Token hygiene.** The comparison `supplied != api_token()` isn't constant-time (`security.py:100-102`). `?token=` is accepted everywhere (`security.py:74-75`), so the token leaks into logs and browser history. The token is printed to stdout (`app.py:40-41`) and changes on every restart, and the `.env` value is ignored (PLAT-4). | Use the cookie flow from PLAT-2 and `compare_digest`. Accept `?token=` only on `/api/events`. Persist the token in a 0600 file in the data dir. Add `tas-sync token show/rotate`. |
| PLAT-22 | **Settings UX gaps.** The Neo4j password and GitHub token can't be set from the UI, because `save_settings_yaml` silently drops `SECRET_FIELDS` (`config_persist.py:78-79`). Saving `sources.yaml` drops its comments (`yaml.safe_dump`). Feature toggles only partly apply live (PLAT-10c). | Store secrets via `keyring` or a 0600 `secrets.env`, behind a write-only UI field. Write `sources.yaml` with `ruamel.yaml` so comments survive. |
| PLAT-23 | **Graph code leaks into core endpoints.** `/api/dashboard` counts `entities`/`edges` (`system_router.py:24-30`) and `/api/sources/stats` scans `entities.props_json` (`sources_router.py:126-132`), even when the graph plugin is off. `config_router.py:15` imports `neo4j_store` at load time. | Let the plugin contribute its stats through a registered hook. Compute core stats from `page_registry` and `page_versions`. |

## Route inventory

68 live operations with every plugin registered. **None has a typed response model**: every 2xx body is a `dict`, `list[object]` or an untyped stream.

- **G** means guarded by `LocalApiGuardMiddleware`, **but only when auth is enabled**. In the default loopback mode nothing is guarded (PLAT-3).
- Paths outside `/api` (`/`, `/{path}`, `/assets`, `/fonts`, `/docs`, `/redoc`, `/openapi.json`) are never guarded.
- **OAS** shows whether the operation is in the committed `web/openapi.json`; ✗ means missing.

| Method | Path | Resp | Auth | OAS | Notes |
|---|---|---|---|---|---|
| GET | `/api/changes` | dict | G | ✓ | `{items,total,limit,offset}`; `severity` and `change_type` are free strings |
| GET | `/api/changes/diff` | dict | G | ✓ | requires `page_id`, `from_version`, `to_version` |
| GET | `/api/changes/digest/{run_id}` | file | G | ✓ | JSON only; doc 11 wants md\|json plus ranges |
| GET | `/api/changes/legacy` | list | G | ✓ | **legacy; remove (doc 11 §8)** |
| GET | `/api/changes/runs` | list | G | ✓ | duplicates `/api/runs` |
| GET | `/api/changes/summary` | dict | G | ✓ | loads every change row into Python |
| GET | `/api/changes/versions` | dict | G | ✓ | |
| GET/PUT | `/api/config` | dict | G | ✓ | PUT accepts paths, bind host and unbounded numbers |
| POST | `/api/config/neo4j/test` | dict | G | ✓ | no body, so CSRF-able |
| GET | `/api/config/schema` | dict | G | ✓ | only `x-tas-group/secret/locked-by-env` |
| POST | `/api/cypher` | dict | G | ✗ | plugin (neo4j) |
| GET | `/api/dashboard` | dict | G | ✓ | overlaps health/stats; counts graph tables |
| GET | `/api/events` | SSE | G | ✓ | token passed via `?token=` |
| GET | `/api/export/{fmt}` | file/202 | G | ✓ | **side-effecting GET**; serves a stale cached file forever |
| GET | `/api/favicon.ico` | 204 | G | ✓ | doesn't belong under `/api` |
| GET | `/api/graph`, `…/entity/{id}`, `…/neighborhood/{id}`, `…/overview`, `…/path` | dict | G | ✗ | plugin |
| POST | `/api/graph/expand`, `/api/graph/rebuild` | dict | G | ✗ | `rebuild` has no body, so CSRF-able |
| GET/POST | `/api/jobs` | list/dict | G | ✓ | capped at 100, no offset; `params: dict[str,Any]` |
| GET | `/api/jobs/active`, `/api/jobs/{id}` | dict | G | ✓ | |
| POST | `/api/jobs/{id}/cancel` | dict (202) | G | ✓ | no body, so CSRF-able (PoC got 202) |
| GET | `/api/jobs/{id}/events` | SSE | G | ✓ | legacy 1 s poll; unused by the frontend |
| GET | `/api/jobs/{id}/logs` | dict | G | ✓ | paged with an `after` cursor |
| GET | `/api/links`, `/api/links/graph` | dict | G | ✓ | |
| GET | `/api/ontology`, `/api/ontology/meta-graph` | dict | G | ✗ | plugin |
| GET | `/api/runs` | list | G | ✓ | **no cap on `limit`** |
| POST | `/api/runs` | dict | G | ✓ | **legacy; remove.** No body, so CSRF can start a full sync |
| GET | `/api/runs/{run_id}/events` | SSE | G | ✓ | legacy; **never terminates** for failed/cancelled runs |
| GET/PUT | `/api/schedule` | dict | G | ✓ | `mode` is a free string |
| GET | `/api/schedule/preview` | dict | G | ✓ | cron preview repeats one time |
| GET | `/api/search` | dict | G | ✓ | `{q,items,count}` |
| GET/POST | `/api/sources` | list/dict | G | ✓ | `scope: dict[str,Any]` is unvalidated |
| GET | `/api/sources/stats` | list | G | ✓ | `json_extract` scan over 66,898 entities |
| PATCH/DELETE | `/api/sources/{id}` | dict | G | ✓ | |
| POST | `/api/sources/{id}/validate` | dict | G | ✓ | |
| GET | `/api/system/features` | dict | G | ✓ | |
| GET | `/api/system/health` | dict | G | ✓ | **2.1 s per call** when Neo4j is enabled but down |
| GET | `/api/system/session` | dict | **exempt** | ✓ | returns the API token (PLAT-2) |
| POST | `/api/targets/resolve` | dict | G | ✓ | |
| GET/PUT | `/api/ui-prefs/{key}` | dict | G | ✓ | any key; a 2 MB value is accepted |
| GET | `/api/vault/tree` | dict | G | ✓ | committed spec lacks `offset` and `limit` |
| GET/PUT | `/api/vault/file` | dict | G | ✓ | |
| POST/PATCH/DELETE | `/api/vault/file` | dict | G | ✗ | vault CRUD (doc 17) |
| POST/DELETE | `/api/vault/folder` | dict | G | ✗ | |
| POST | `/api/vault/trash/restore` | dict | G | ✗ | |
| GET | `/api/vault/backlinks`, `/api/vault/resolve` | dict | G | ✗ | |
| GET | `/api/vault/search`, `/api/vault/conflicts` | dict | G | ✓ | |
| GET | `/`, `/{full_path}` | html | none | — | SPA |
| — | `/docs`, `/redoc`, `/openapi.json` | — | **none** | — | outside the `/api` guard; Swagger assets load from a CDN |

## Production modes

**(a) Single-user desktop**
- Auth that is secure by default: Host and Origin checks always on, plus a cookie session (PLAT-1/2/3).
- `platformdirs` defaults and a `tas-sync init` command (PLAT-11).
- One config source of truth, with each field's source shown (PLAT-4/10).
- Schedule catch-up after missed runs, or integration with the OS scheduler (PLAT-5).
- Logs and notifications (PLAT-9), and graceful shutdown (PLAT-12).
- Backup and DB maintenance (PLAT-13).
- Optional: `serve --open` or a tray icon.

**(b) Docker on a LAN**
- **Access:**
  - a login flow
  - allowed-hosts and trusted-proxy settings
  - TLS through a reverse proxy (with a Caddy or Traefik compose example)
- **Secrets:**
  - Docker secrets instead of env-var passwords
  - no `changeme` default
  - Neo4j ports 7474/7687 not published on all interfaces
- **Operations:**
  - a single in-app scheduler
  - a lease-based lock (PLAT-6)
  - `stop_grace_period`
  - an HTTP healthcheck (PLAT-18)
  - templates shipped as package data (PLAT-11)
- **Documentation:** a warning not to put SQLite WAL on a network file system or a Windows bind mount.

**(c) Shared team server**
- **Database:** stay on single-node SQLite and back it up with Litestream. A Postgres port would be XL because of FTS5, `json_extract` and `ON CONFLICT`.
- **Authentication:** run behind `oauth2-proxy` (Entra ID or Autodesk SSO) and trust identity headers only from a configured proxy.
- **Roles:**
  - `viewer`: vault and changes
  - `editor`: user regions and notes
  - `admin`: sources, settings, schedules and jobs
- **Also needed:**
  - an audit log
  - per-user UI preferences
  - personal access tokens
  - `/api/v1`
  - webhooks
- **Vault distribution:** for many readers, prefer a git-backed vault (one commit per run, read with Obsidian Git) or a read-only static export over multi-user editing.

## Strengths to keep

- **The guard works when it's enabled.** In token mode, `Host: evil` and cross-origin POSTs both get 403. There is no CORS middleware, which is the safe default.
- **Secrets are masked in `/api/config`.** It returns `null` plus a `*_set` flag, and secrets are never written to YAML.
- **The job model is solid.** It has:
  - typed SSE events, phases and ETA
  - cooperative cancellation
  - a throttled `ProgressReporter`
  - startup recovery of stale jobs
  - a `409 job_active` response that includes the active job
- **SSE is stable.** The 15 s heartbeat holds, no subscriber leaked across 20 connect cycles, queues are bounded with drop-oldest, and a new connection gets only a snapshot.
- **The highest-risk inputs are validated.** Cron is checked before it's saved (`99 * * * *` → 400). Source IDs must match a regex. Path updates need an ownership marker and must not overlap.
- **The SQLite setup holds up.** It uses WAL with `busy_timeout`, warm endpoints respond in 75 ms or less (health aside), and FTS/LIKE input is escaped.
- **The router split is clean.** Routers are thin wrappers over `Store`, and the plugin hook is the right seam.

## Planned but not implemented (doc ref → status)

| Ref | Item | Status |
|---|---|---|
| 11 §1.6 / lesson 2026-10-14 | Response models on every endpoint → generated TS client | ✗ 0/68 typed; TS types written by hand |
| 11 §8 | Remove `POST /api/runs`, `GET /api/runs/{id}/events`, `GET /api/changes/legacy` and the side-effecting export GET; add `/api/artifacts/{job_id}` | ✗ all still live |
| 11 §8 | `/api/pages`, `/api/pages/{id}`, `…/versions`, `…/diff?mode=text\|semantic`, `/api/runs/{id}` | ✗ versions and diff exist under `/api/changes/*`; no semantic mode or run detail |
| 11 §8 | Changes filters `event, category, origin, since`; digest `?from_run&to_run&format=md\|json` | ✗ only `change_type`, `severity` and `q`; the digest is per run and JSON only |
| 11 §5 | `GET /api/jobs/{id}/plan` | ✗ CLI `--plan` only |
| 11 §9 | Single progress writer; snapshots kept out of the ring; cron preview advances; `misfire_grace_time`; scoped schedules; `render` job kind | ✗ all six. Done: snapshot-only on connect, validate-before-persist, gated plugin kinds |
| 11 §5 | Lock held for all vault-writing kinds | ✗ sync only, and not atomic |
| 11 §14 | Pydantic constraints, restart-required flags, nested config, raw retention | ✗ |
| 11 §12 / 14 R8 exit | Core runs with `features.graph=false` and no graph deps | ✗ graph imports are coupled; graph deps are core deps |
| 14 R9 | OpenAPI drift check in CI | ⚠ exists, but the artifact is stale and plugins are excluded, so CI is red |
| 14 R9 | Retention job (raw + job logs) | ⚠ job_logs only, with a hardcoded 14 d |
| SPEC.md:61-65 | Token "auto-generated if unset" | ✗ docs are wrong (auth is off on loopback) |
