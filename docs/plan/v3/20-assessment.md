# 20 — Assessment: where tas-sync stands

Date: 2026-10-21/22 · Commit `a7645a7` · Status: **proposed — all 10 audits incorporated**. The pipeline, live-journey and visual/accessibility audits were cut short by a usage limit. Their findings were completed from saved probe outputs, partly re-run read-only on a DB snapshot, and are marked *partial* in their files.

## 1. Verdict

tas-sync has the right core idea and a lot of genuinely good machinery: CDN-based discovery, content-addressed raw HTML, deterministic graph rebuilds, solid SQL parameterisation, DOMPurify-sanitised previews, a job/progress model with SSE, and a vault writer with protected regions. **It is not production-ready.** The gaps are not mostly missing features; they are about trust:

1. **It is unsafe by default.** On the default loopback setup, any web page the user visits can drive the whole API, including rewriting data directories, fetching arbitrary URLs, and editing or deleting vault notes. The LAN and Docker setups are worse.
2. **It doesn't tell the truth about itself.** Schedules can silently never fire, cancelled runs are recorded as `failed`, failed jobs point to empty logs, PageRank is silently zero, and CI has never run on any v2 work.
3. **The seams that should catch bugs are switched off.** There is no typed API contract (0 of 56–68 operations typed; the "generated" client is hand-written), the e2e suite defaults to the developer's live server, and the axe gate ticked in doc 17 was never installed.
4. **The real vault has never received v2 output, and the v2 data model is half-migrated.** Only 5 of 6,322 `APS/` notes were written by the v2 writer; the rest are 2026-10-07 v1 renders, and about 70% (4,406) have empty bodies (VAULT-1, VAULT-3). v1 notes lack a `page_id` and a manifest row, so the writer treats them as user-owned and skips them forever. Legacy `page_key`/`snapshots` still drive diffs and the graph. The vault manifest knows 5 of 6,328 notes, the note index has 5 rows, and the link table is empty. Ownership checks, backlinks, the Links view and the graph all inherit this.
5. **Core interactions and the recovery path are broken.** Mouse users can't use any modal dialog: the vendored weave-shadcn overlay is stacked above the dialog (UX-1). The `reparse` command, which is the documented way to fix empty notes, forks 560 page identities, records 56k noise changes and never finishes its run (PIPE-1). The diff engine misses SDK member removals entirely (PIPE-4), and no semantic change has ever been recorded on real data (PIPE-5).
6. **It works only from a source checkout.** `repo_root` discovery breaks pipx, wheel and Docker installs (templates and config go missing), and graph libraries are hard imports even with the graph turned off.

None of this needs a rewrite. Most Critical items are S–M fixes. The larger work is finishing what v2 started, then building the differentiators that make the tool worth running.

## 2. Positioning: what tas-sync is for (research)

APS now publishes an official "APS Docs" agent skill that reads the **same** CDN tas-sync scrapes, using the same 26 source IDs (IDEA research §APS). Fetching the current page is therefore a commodity. tas-sync's durable value is what that skill lacks:

- **History and semantic diffs**: what changed, when, and how severe.
- **Alerts and digests**: change summaries per interval, pushed to the user.
- **A curated, offline, editable knowledge base**: the Obsidian vault plus user notes.
- **Relationships**: endpoints ↔ scopes ↔ resources ↔ SDKs ↔ guides.
- **Agent access to all of the above** through an MCP server. There is no official APS developer-docs MCP server today.

v3 prioritises accordingly. Trust and safety come first, then finishing the core, then the differentiators (alerts, MCP, relationships), then the agnostic adapters.

## 3. Scorecard

Rating = production readiness today: 🔴 blocker · 🟠 significant gaps · 🟢 good enough with polish.

| Area | Rating | Why (key IDs) |
|------|--------|---------------|
| Security defaults | 🔴 | Host/Origin guard skipped when auth is off, which is the default (SEC-1, PLAT-3). `--host 0.0.0.0` exposes everything unauthenticated (PLAT-1). The token is handed to `Host: localhost` spoofers in Docker (PLAT-2, OPS-1). Config API can repoint data dirs (SEC-2). SSRF via URL resolve (SEC-4). |
| API contract | 🔴 | No response models; stale `openapi.json`; hand-written TS models; five or more error shapes; free-string enums (PLAT-7, FE-7, OPS-10). |
| Jobs, scheduler, locking | 🔴 | Interval schedule resets on restart and drops missed runs (PLAT-5). The "exclusive" lock was held by more than one process in 5/5 race trials (PLAT-6). Status vocabulary mismatches (PLAT-8). One worker, no queue (PLAT-15). |
| Observability | 🔴 | No logging framework, empty job logs, swallowed errors, no alerts (PLAT-9, GRAPH-2). |
| Content pipeline | 🔴 | `reparse` unsafe (PIPE-1). Stored data lossy, so recovery needs raw HTML (PIPE-2). Identity depends on TOC order and `cdn_source` (PIPE-3). Diff misses SDK member removals and invents whitespace changes (PIPE-4). 0 semantic changes ever recorded (PIPE-5). Renderer leaves 4,464 notes with broken `/en/docs` links (PIPE-6). Upstream renames ("Forma APIs" for ACC) move folders silently (PIPE-7). One TOC failure fails every source (PIPE-8). |
| Vault and Obsidian fit | 🔴 | v1 notes skipped forever by the v2 writer (VAULT-1). "Sync now" from Add-from-URL archives everything outside its scope (VAULT-2). 70% empty bodies (VAULT-3). CRLF vs LF makes saving tool notes fail on Windows (VAULT-4). User text silently lost in edge cases (VAULT-5). One bad YAML file fails every later sync (VAULT-6). The PUT API can write `.obsidian/plugins/*.js` (VAULT-10). Search, backlinks and Links cover 5 notes (VAULT-11). Obsidian format: 2,199 invalid tags, 2,846 broken `/en/docs/…` links, 0 wikilinks, 24–503 paths over 260 characters. |
| Frontend code | 🟠 | Strict TS and clean typecheck. But: wrong-note overwrite on tab switch (FE-1, Critical), protected-region guard bypassable (FE-2), Settings infinite render (FE-3), 909 KB gzip loaded on every route vs a 400 KB budget (FE-4). |
| UX and accessibility | 🔴 | Dialogs reject mouse input app-wide (UX-1). "HEALTHY" shown next to a 4% success ratio (UX-2). 13 nav items and an optional-Neo4j banner as the first thing users see (UX-3). Changes can't answer "what changed" (UX-4). axe: 661 contrast failures, 58 unnamed buttons, 12 unlabeled inputs (UX-5). The existing e2e suite passed despite all of this. |
| Graph / Explore | 🟠 | Mechanically sound and deterministic, but built from stale tables (GRAPH-1), PageRank 0 everywhere (GRAPH-2), garbled node names (GRAPH-5), and it answers few real questions (GRAPH-7). Cypher read-only not enforced (GRAPH-4, SEC-7). |
| Quality gates and CI | 🔴 | CI never ran on R0–R9 and is red (OPS-2). Tests can write into the real vault (OPS-3). Tests are non-hermetic (OPS-4). E2E and axe gates are weak or missing (OPS-11, FE-9). |
| Packaging and deployment | 🔴 | Non-editable installs broken (OPS-5, PLAT-11). Clean clone serves a blank SPA (OPS-6). Compose topology splits config and schedulers and hides the vault in a named volume (OPS-7). The healthcheck causes about 75k CDN requests per day (OPS-8, PLAT-18). |
| Docs and DX | 🟠 | Good README intent, but docs drift on token behaviour and bundle; plans still say "proposed"; 12–13 setup steps with a hidden vault-path trap (OPS-19, OPS-21). |

### Counts so far (before de-duplication)

| Audit | Critical | High | Medium | Low |
|-------|---------:|-----:|-------:|----:|
| Security (SEC) | 2 | 2 | 5 | 3 |
| Platform (PLAT) | 2 | 9 | 7 | 5 |
| Pipeline (PIPE) | 2 | 5 | 4 | 2 |
| Vault (VAULT) | 3 | 9 | 10 | 4 |
| Frontend (FE) | 1 | 8 | 13 | 5 |
| UX & accessibility (UX) | 1 | 4 | 3 | 2 |
| Graph (GRAPH) | 0 | 7 | 8 | 3 |
| Quality & ops (OPS) | 1 | 11 | 9 | 2 |
| **Total (152)** | **12** | **55** | **59** | **26** |

Several findings describe the same defect from different angles (for example SEC-1 = PLAT-3; PLAT-2 ≈ OPS-1 ≈ SEC-6; PLAT-7 = FE-7 = OPS-10; GRAPH-2 = OPS-16; PLAT-18 = OPS-8). [25-roadmap.md](25-roadmap.md) merges them into single work items while keeping every ID traceable.

## 4. v2 items marked done that are not

The 2026-10-14 lesson ("phases shipped done while the product was broken") has recurred in a milder form. These boxes are ticked in `docs/tasks/todo.md` or in the v2 docs, but the audits found otherwise:

| Claimed (where) | Reality | IDs |
|-----------------|---------|-----|
| Generated OpenAPI client and typed seams (R6) | `models.ts` is hand-written; 0 typed response schemas; spec stale by 4–20 operations | PLAT-7, FE-7, OPS-10 |
| CI runs pytest, ruff, build, OpenAPI drift, Docker (R9) | Workflow triggers only on `main`/`master`, which hasn't moved since PR #1; it would fail at ruff | OPS-2 |
| Static bundle and egg-info untracked (R9) | `static/index.html`, `build/lib/**` and egg-info are still tracked; a clean clone serves a blank SPA | OPS-6, OPS-17 |
| Core installs and runs without graph deps (R8 exit) | CLI and web app fail to import without `networkx` | GRAPH-10, PLAT-11 |
| Note index, FTS and links (R2) | `note_index` 5 rows, `note_links` 0, manifest 5 of 6,328 | GRAPH-6, SEC-3 |
| Lock taken before work (R0) | Lock exists but is non-atomic and PID-only | PLAT-6 |
| Cron preview fix (R0) | Preview still repeats one timestamp | PLAT-5 |
| Changes pagination (P4) | Lost in the R7 rebuild; 40 rows reachable | FE-6 |
| Graph export fix B-H9 (P5) | Cypher export still invalid; JSON-LD has no edges | GRAPH-9 |
| Vault invalidation after sync (doc 16 V0.7) | Expanded folders show stale contents | FE-10 |
| Playwright + axe gate (doc 17 P5) | axe not installed; smoke fails only on React #185 | FE-9, OPS-11 |
| Docker dashboards and templates (B-H3) | Half-fixed: Docker vaults lack `_Dashboards/` and `_Meta/` | OPS-5, PLAT-11 |

**Process fix** (goes into `lessons.md` and the roadmap's definition of done): a box is ticked only by a link to a CI run where that item's *Verify* check passed.

## 5. Cross-cutting root causes

| # | Root cause | Symptoms (IDs) | Fix direction |
|---|------------|----------------|---------------|
| RC-1 | Security posture is tied to the auth flag instead of being always-on | SEC-1, SEC-6, PLAT-1, PLAT-2, PLAT-3, OPS-1 | Host/Origin/content-type checks always run; token required off-loopback; token never served to non-loopback clients; cookie session |
| RC-2 | No enforced contract between backend and UI | PLAT-7, PLAT-8, FE-7, OPS-10, the four live FE/BE mismatches | Pydantic response models and enums, one error envelope, real codegen, drift check that includes plugin routes, schemathesis |
| RC-3 | Gates exist on paper only | OPS-2, OPS-3, OPS-11, FE-9, §4 above | All-branch CI as required checks; sandboxed tests; strict smoke with axe; visual baselines |
| RC-4 | v2 migration stopped halfway (legacy keys still primary; vault never adopted; indexes never backfilled) | VAULT-1, VAULT-3, VAULT-11, GRAPH-1, GRAPH-6, SEC-3, PIPE-1, PIPE-2, PIPE-3, PIPE-5 | Finish the `page_id` cut-over; backfill manifest, note index and links; retire `snapshots`; reparse on parser version bump |
| RC-5 | Errors are swallowed instead of surfaced | PLAT-9, GRAPH-2, PLAT-5, PLAT-8 | Structured logging to file and job logs; typed run outcomes; health and staleness checks; notifications |
| RC-6 | Repo-checkout assumptions | PLAT-11, OPS-5, OPS-6, OPS-9 | `platformdirs` workspace, package-data defaults, `tas-sync init`, wheel-built UI |
| RC-7 | Graph built as a technology showcase rather than around user questions | GRAPH-5, GRAPH-7, GRAPH-13 | API relationship and impact layer: relationships in the vault, question-driven Explore, typed queries shared with CLI and MCP |

## 6. Top risks if nothing changes

1. A malicious or compromised web page, opened while the dashboard runs, rewrites or deletes vault content, or plants an Obsidian plugin (SEC-1/2/3, VAULT-10).
2. A user clicks "Sync now" on a single page and the rest of the vault is archived (VAULT-2).
3. A user edits a note in tab A, switches to tab B, saves, and overwrites B with A's text (FE-1).
4. Weekly syncs silently stop after a restart; the vault goes stale with no warning (PLAT-5, PLAT-9).
5. A developer runs the tests or e2e suite and their real vault is modified (OPS-3, FE-9, VAULT-25).
6. Every fix lands without CI, so regressions ship unseen (OPS-2).
7. Someone runs `tas-sync reparse` to fix empty notes and corrupts page identity and change history (PIPE-1). M0 adds a guard.

## 7. Where to go next

[25-roadmap.md](25-roadmap.md) turns all 152 findings and 20 ideas into milestones M0–M9. "Production ready" (1.0) is the end of M5. Its open questions (§6) need the owner's answers before M2.
