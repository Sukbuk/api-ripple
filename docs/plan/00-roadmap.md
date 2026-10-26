# 00 — Plan Index & Phased Roadmap

Date: 2026-10-12 · Status: P0–P5 implemented. **Superseded by [v2/](v2/README.md) (2026-10-14)** — see [v2/10-second-opinion.md](v2/10-second-opinion.md) for defects found after P5.

## Documents
| Doc | Purpose |
|-----|---------|
| [SPEC.md](SPEC.md) | Original product spec (update after P4, see below) |
| [01-bug-audit.md](01-bug-audit.md) | 3 Critical / 11 High backend + 8 High frontend findings, medium/low lists, test plan |
| [02-job-progress-spec.md](02-job-progress-spec.md) | Job runner redesign, progress events, Job Tray, toast rules, cancel |
| [03-ui-ux-spec.md](03-ui-ux-spec.md) | IA, shell, onboarding, per-page specs, state catalogue, a11y, responsive, validation protocol |

## Decisions captured
Audience: internal devs/doc owners (Advanced tools behind progressive disclosure) · Single-user localhost (no accounts, but harden against CSRF/DNS-rebinding/path abuse) · Progress UX: global job tray + toasts · Light/dark/system + tablet-responsive · Must use weave-shadcn tokens.

## Open questions / risks
1. **`@adsk/weave-shadcn` is `file:../weave-shadcn`** and that sibling directory is not in this checkout — confirm where it lives / publish to the internal registry so clean clones and CI can build. (Blocks P3 verification on other machines.)
2. Commit the built `source/tas_sync/web/static` bundle, or build in CI/Docker only? (Recommend: stop committing; build in Dockerfile and `tas-sync serve` fallback message.)
3. Neo4j Enterprise image licence for wider internal rollout; consider Community + read-only user, or SQLite-only graph mode as a default so new users aren't gated on Neo4j.
4. Should vault swap preserve user content (`.obsidian/`, own notes)? Plan assumes **yes** (B-M8).
5. Retention policy for snapshots/raw pages/job logs (plan proposes 14 days logs; snapshots TBD).

## Phases

Estimates are focused-engineering days for one developer, incl. tests.

### P0 — Safety & correctness foundation (≈5–6 d) — *do first; blocks everything*
- Job runner off the event loop, startup recovery, worker in lifespan, scheduler thread fix, WAL (B-C1, B-C2, B-H7, B-M2, B-M3)
- Failed/cancelled run handling, never swap on cancel/failed source (B-H4)
- Config path validation + ownership marker; local API token + Host/Origin check; honour `ui_bind_host` (B-C3, B-H10)
- Settings precedence fix (B-H2)
- Read-only Cypher (`READ_ACCESS`, timeout, limit) (B-H1)
- Tests for all of the above
**Exit:** busy → 409; server restart recovers; cancel leaves vault intact; env beats yaml; all P0 tests green; manual: Neo4j push no longer freezes `/api/events`.

### P1 — Job progress platform (backend) (≈4–5 d)
- `ProgressReporter`, phases per kind, `job_logs`, SSE v2 (ids, replay, heartbeat, `data_changed`), cancel tokens for all kinds, all long ops through queue, partial status (spec 02 §3; B-H8, B-H11, B-M1, B-M14, B-M9 progress)
- Data fixes that change progress semantics: transactional graph rebuild (B-H6), emit-on-failure (B-H5), Neo4j keyset/`execute_write`/labels/pagerank (B-M4–M7)
**Exit:** acceptance criteria 2–6 of spec 02 pass via API tests (no UI needed).

### P2 — Frontend foundation (≈4 d)
- Fonts, theme provider/switcher, `ApiError`, Query defaults, `JobEventsProvider`, `useJobAction`, `PageHeader`, `StateBoundary`, titles, 404/error boundary, dead deps, tsconfig fix, test harness (Vitest/RTL/MSW, Playwright, axe)
- Capture "before" screenshots
**Exit:** every existing page uses shared hooks; no silent mutation failures; theme persists; fonts load.

### P3 — Shell + Job Tray + toasts + Overview/onboarding (≈6–7 d)
- Grouped icon sidebar, responsive drawer, TopNav, StatusBar, command palette v2
- Job Tray, toast rules, Jobs page + drawer
- Overview (health hero, KPIs, recent changes/runs, alerts) + setup checklist
**Exit:** spec 02 acceptance 1,3,7,8,9; spec 03 §5 first-run test passes with ≥4/5 users unaided.

### P4 — Page upgrades (≈7–8 d)
- Changes (filters/pagination/detail), Graph (mounted canvas, toolbar, legend, inspector, setup state, table view), Sources (CRUD), Schedule (RHF+zod), Settings (tabs, test connection, maintenance), Search, Cypher v2, Ontology
- Backend support: `portal_url` join in entity detail, paginated changes API with timestamps, `/api/sources/stats` as single call, source id regex (B-M12), FTS escaping/limits (B-M13), search endpoint wiring
**Exit:** spec 03 §12 visual validation passes (light/dark × 4 widths × states); axe clean; CLS < 0.05.

### P5 — Data quality, Docker, hardening (≈5 d, parallelisable with P4)
- Docker fixes (B-H3, B-L1–L3), vault swap managed-folders (B-M8, B-M17), exports (B-H9), projection bug (B-M15), diff coverage (B-M16), sources/SDK tracker resilience (B-M12), retention (B-M9), cross-process lock (B-M18), remaining Low items
- Update `SPEC.md` (dashboard section, security model, job model), `README.md`, fix `AGENTS.md` path typos, untrack `egg-info`
**Exit:** `docker compose up` produces a working sync + swap on a clean machine; all audit items closed or explicitly deferred in `docs/tasks/todo.md`.

Total ≈ 31–35 focused days; P0→P3 (≈20 d) delivers the progress UI, new shell and first-run experience; P4/P5 can overlap.

## Sequencing rationale
P0 first because the freeze/stale-job/path-deletion bugs make any progress UI untrustworthy or unsafe. P1 before P3 so the UI is built against a stable event contract. P2 before P3/P4 so pages share one error/loading/job pattern instead of 9 bespoke ones.

## Definition of done (per task, per AGENTS.md)
Tests added and passing (`pytest`, `npm test`, Playwright); behaviour diffed against `feat/plans`; screenshots for UI changes; `docs/tasks/todo.md` review section updated; prompt appended to `PROMPT_HISTORY.md`; lessons recorded in `docs/tasks/lessons.md` after any correction.

## Risks
| Risk | Mitigation |
|------|-----------|
| Threading the pipeline introduces SQLite contention | WAL + busy_timeout + short transactions; load test with progress at 250 ms |
| SSE through proxies/browsers drops | Heartbeat + `Last-Event-ID` + polling fallback |
| Token/Host hardening breaks `vite dev` proxy | Dev token via env, allow `localhost:5173` origin in dev only |
| Weave components lacking (e.g. no Stepper variant needed) | Check exports first (audit lists `Stepper/StepIndicator`, `Progress`, `Sheet`, `Pagination`, `Toolbar`); compose from primitives if absent |
| Scope creep in UI | Each page spec has exit criteria; defer items listed under P4 "stretch" (meta-graph, path finder) if late |
