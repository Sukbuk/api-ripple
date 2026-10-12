# 02 — Job Progress, Notifications & Cancellation Spec

Status: proposed · Decisions (confirmed with user): **global job tray + toasts**, single-user localhost.
Fixes bugs B-C1, B-C2, B-H4, B-H7, B-H8, B-H11, B-M1–M3, B-M9, B-M14, F-H1, F-H2, F-H4, F-M2.

## 1. Goals

Every action that waits on the server gives immediate, truthful, recoverable feedback: it acknowledges within 100 ms, shows what phase it is in and how far along, survives page navigation and reload, can be cancelled where safe, and ends with a clear result (success / partial / failed / cancelled) and next step.

## 2. Today (summary)

Five job kinds (`sync`, `reparse`, `graph_rebuild`, `neo4j_sync`, `export`) in a one-slot queue (`jobs` table). Only `sync` reports progress (`pages_done/total` per batch); no phases, logs, or progress events on the SSE bus; job bodies run on the event loop and freeze the server; `busy` returns 200; cancel works only for `sync`; graph rebuild and export bypass the queue. Full detail: [01-bug-audit.md](01-bug-audit.md).

## 3. Backend design

### 3.1 Execution model
- Worker started in app lifespan; one worker, **one active job** (explicit: queue depth ≤ 1 pending is allowed; further requests → 409).
- Each job body runs in `asyncio.to_thread`. A `ProgressReporter` (thread-safe) is passed in; it writes to the DB and publishes to the event bus via `loop.call_soon_threadsafe`.
- All long operations go through the queue: sync, reparse, graph rebuild, Neo4j push, export (also scheduler and legacy `/api/runs`, `/api/graph/rebuild`, `/api/export/*`).
- Startup: mark `jobs`/`runs` left `running` as `interrupted` (once, not in `init_schema`).
- Cross-process lock (lock row with PID + heartbeat) so cron/CLI/dashboard can't run `sync` concurrently.
- SQLite: WAL, `busy_timeout=15000`, column-wise `UPDATE`s.

### 3.2 Job model (additive migration)

```
jobs: id, kind, status, params_json, created_at, started_at, finished_at,
      phase_key, phase_index, phase_count,           -- NEW
      progress_json {done,total,unit,pct,eta_s},      -- NEW shape
      cancel_requested, run_id, result_json, error_json
job_logs: id, job_id, ts, level, message             -- NEW (retain 14 days / 5k rows per job)
```
Status: `queued → running → completed | partial | failed | cancelled | interrupted`.
- `partial`: finished but below success threshold / some sources failed (replaces "completed with exit_code 1").
- `error_json`: `{code, message, hint, retryable}` (human message + remediation hint, e.g. `neo4j_unconfigured` → "Set a Neo4j password in Settings").

### 3.3 Phases per kind

| Kind | Phases (key: unit) | Cheap total source |
|------|--------------------|--------------------|
| `sync` | `discover`: sources · `fetch`: pages · `parse_render`: pages · `sdk`: repos · `swap`: step · `graph`: step | enabled sources; TOC page count |
| `reparse` | `reparse`: pages | `COUNT(*) FROM pages` |
| `graph_rebuild` | `project`: pages · `metrics` (PageRank) · `load` · `index` (FTS) · optional `neo4j` (as skipped-with-warning if unconfigured) | page count |
| `neo4j_sync` | `connect` · `constraints` · `nodes`: entities · `edges`: edges · `prune` | `COUNT(*)` entities/edges |
| `export` | `collect`: entities · `write`: bytes/format | counts |

Reporter API: `phase(key, total=None, label=None)`, `advance(n=1, message=None)`, `log(level, msg)`, `check_cancel()` (raises `JobCancelled`). Writes are throttled (≥250 ms or phase change); events carry deltas, DB gets latest snapshot.

### 3.4 Cancellation
Cooperative `threading.Event` token per job, checked at batch boundaries (pages, graph batches, Neo4j batches). In-flight fetch tasks cancelled via `gather` cancellation.
- Safe to cancel: all kinds *before their commit point*. Commit points: vault swap (sync), single-transaction load (graph rebuild), end of batch (Neo4j — old generation retained; partial generation pruned on next push).
- UI states "Cancelling…" until job reports `cancelled`; cancel on a terminal job is a no-op (`409 already finished`); vault is never swapped on cancel (B-H4).
- `finally` always finishes the run/job row and removes staging.

### 3.5 API

| Endpoint | Change |
|----------|--------|
| `POST /api/jobs {kind, params}` | `201` + job on enqueue; **`409`** `{error:"job_active", job}` if busy. |
| `GET /api/jobs?limit≤100&status=` | Returns phase/progress/duration. |
| `GET /api/jobs/{id}` | Full job incl. `error_json`, `result_json`. |
| `GET /api/jobs/{id}/logs?after=<id>` | Incremental logs. |
| `POST /api/jobs/{id}/cancel` | Idempotent; `202` while running, `409` if terminal. |
| `GET /api/events` (SSE) | Typed events, `id:` lines, `Last-Event-ID` replay (ring buffer 500), 15 s heartbeat comment, bounded queues. |

SSE events (`event:` name → data):
`job_queued`, `job_started`, `job_phase {job_id, phase_key, index, count, label}`, `job_progress {job_id, done, total, unit, pct, eta_s, message}`, `job_log {job_id, level, message}`, `job_completed|job_partial|job_failed|job_cancelled {job_id, result|error}`, `data_changed {resources:["runs","changes","graph",…]}` (drives React Query invalidation). On subscribe: server sends one `snapshot` event with the active job.
Fallback: if SSE drops, client polls `GET /api/jobs/active` every 2 s until reconnected.

## 4. Frontend design

### 4.1 State plumbing
- `JobEventsProvider` (one `EventSource`, auto-reconnect with backoff, `Last-Event-ID`) exposes `useActiveJob()`, `useJob(id)`, `useJobLog(id)` (Zustand-free: `useSyncExternalStore` over a small store).
- Event → `queryClient.invalidateQueries` map: `job_completed(sync)` → runs, changes, stats, sources; `(graph_rebuild|neo4j_sync)` → graph, ontology, health; `data_changed` generic.
- `useJobAction(kind)` hook: confirms if destructive, POSTs, handles `201 / 409 / network error`, sets button pending state, returns `{start, isStarting, activeJob}`. All buttons (sidebar, Overview, palette, Graph "Rebuild", Settings export) use it — one code path.
- `api()` throws typed `ApiError {status, code, message, hint}`; React Query `retry: (n, err) => err.status>=500 && n<2`.

### 4.2 Surfaces (progressive, each with a single job)

1. **Immediate (≤100 ms)** — clicked button → pending (spinner, `aria-busy`, disabled); toast "Sync started" with **View** action.
2. **Global Job Tray** (`TopNav` right slot + StatusBar):
   - *Collapsed*: chip `● Syncing · Fetching pages 412/1,830 · 22%` with thin `Progress` underline; idle shows last result chip (`✓ Synced 3 h ago`).
   - *Expanded* (Popover/Sheet): phase stepper (`StepIndicator` ✓ Discover › ● Fetch › Parse › SDK › Swap › Graph), determinate bar (indeterminate when `total` unknown), ETA, elapsed, live log tail (last 5 lines), **Cancel**, **Open full log**.
3. **Inline on the originating page** — Overview "Run sync" card morphs into a progress card; Graph page shows non-blocking top banner "Rebuilding graph… 60%" while canvas stays mounted; Sources "Validate" per-row spinner → result badge persisted in row.
4. **Toasts (`notify`)** — rules:
   - Started: info, 3 s, action *View*.
   - Completed: success, 6 s, summary ("1,830 pages · 14 changes") + action *View changes*.
   - Partial: warning, persistent until dismissed, action *View errors*.
   - Failed: error, persistent, shows `error.message` + `hint`, actions *Retry* / *View log*.
   - Cancelled: neutral, 4 s.
   - Settings/schedule/source saves: success "Saved" (2 s); validation errors inline in the form, not toast.
   - Dedupe per `job_id+status`; no toast for `job_progress`; if the user is on `/jobs` with that job open, suppress start/complete toasts.
   - Position bottom-right, `role="status"` (errors `role="alert"`), pause on hover/focus.
5. **Jobs page** — table with status `Badge`, relative `Timestamp`, duration, phase, progress; row → detail drawer with full log, params, result, error, *Retry*; cancel for `queued` and `running`.
6. **Tab title & favicon** — `(22%) Syncing · TAS Sync` while active; restores after. Optional browser `Notification` on completion when tab hidden (opt-in in Settings).

### 4.3 Action → feedback matrix

| Action | Duration class | Pattern | Cancel |
|--------|---------------|---------|--------|
| Run sync | minutes | Tray + toasts + inline card, per-phase stepper | yes |
| Reparse (new UI entry on Overview/Settings "Maintenance") | minutes | Tray + toasts | yes |
| Rebuild graph | 10 s–minutes | Tray + inline banner (Graph/Ontology) | yes |
| Push to Neo4j | 10 s–minutes | Tray + inline banner; auto-offered after rebuild ("Push now?") | yes (batch) |
| Export | seconds | Toast "Preparing export…" → completes → download link toast | yes |
| Validate source | 1–10 s | Row spinner + result badge | no |
| Cypher run | 0.1 s–30 s | Button spinner, timer, result skeleton; query timeout shown | yes (abort) |
| Graph load / expand | <3 s | Overlay spinner on canvas (never unmount) | no |
| Save settings/schedule | <0.3 s | Button pending → toast "Saved"; "restart required" `Banner` if field needs it | no |
| Source toggle | <0.3 s | Optimistic + rollback on error | no |
| Health/connection loss | n/a | Persistent `Banner` "Lost connection to TAS Sync… retrying" | n/a |

Skeletons for first data load (never on refetch); `staleTime` ≥ 15 s to avoid flicker.

## 5. Accessibility & motion
Progress via `<Progress aria-valuenow …>` + visually-hidden live region announcing phase changes and every 25 % (not every tick); focus not stolen by toasts; all tray controls keyboard reachable (`Alt+J` toggles tray); `prefers-reduced-motion` → no animated stripes, no pulse.

## 6. Acceptance criteria
1. Starting any job shows pending state ≤100 ms and a toast; double-click never queues two jobs; second job attempt shows "Already running" with link.
2. During `neo4j_sync`, `/api/health` and `/api/events` remain responsive (<200 ms) — event loop not blocked.
3. Progress visible and monotonic for all five kinds; phases shown; reload page mid-job restores tray state in <1 s.
4. Kill server mid-job, restart → job shows `interrupted`, new job can start.
5. Cancel works for each kind within one batch interval; vault unchanged after cancelled sync.
6. Failed job surfaces `message + hint`; Retry works.
7. Pages auto-refresh data when a job completes (no manual reload).
8. Mutation failures (offline, 4xx, 5xx) always show an error; none are silent.
9. axe: no violations on tray/toasts; screen reader announces start/complete.
