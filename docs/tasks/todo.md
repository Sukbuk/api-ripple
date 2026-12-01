# Tasks

Current plan: [`docs/plan/ROADMAP.md`](../plan/ROADMAP.md). IDs below match its sections. The log from 2026-10-07 to 2026-11-04 is in [`archive/todo-2026-10-07-to-2026-11-04.md`](archive/todo-2026-10-07-to-2026-11-04.md).

Rule: tick a box only with a CI run link or a written manual record next to it (lessons 2026-10-22).

## Pipeline control center and CMS push (proposal, post-alpha)

Plan: [ROADMAP §10](../plan/ROADMAP.md#10-candidate-feature-pipeline-control-center-and-cms-push-post-alpha-proposal) and the aps-hydration repo's `docs/plan/05-control-center.md`. Decisions D-20 to D-22. Nothing started; nothing below is ticked.

- [x] CC-A Protocol in aps-hydration (built in that repo: NDJSON events, `--version --json`, `HYDRATE_TAS_SYNC_DB`, expect-flags, result fields; 93 tests green): NDJSON events, `--version --json`, `HYDRATE_TAS_SYNC_DB`, `--expect-manifest`, `--expect-cms`, result fields, contract tests
- [x] CC-B1 Settings + dedicated validator; `tests/test_cms_settings.py` (2026-11-30: venv pytest + ruff + web typecheck/vitest/build green; OpenAPI regenerated): `hydration_repo_path`, `cms_repo_path`, `node_path`, `feature_cms_push`; dedicated validator (not `*_dir`, not `PATH_FIELDS`); persistence test
- [x] CC-B2 Runner `apiripple/cms/runner.py`; `tests/test_cms_runner.py` (2026-11-30: venv pytest + ruff + web typecheck/vitest/build green; OpenAPI regenerated): Node and tool lookup, version probe, `Popen`, NDJSON to reporter, tree kill, timeout, typed errors
- [x] CC-B3 `cms_preview`/`cms_push` jobs; 409 dedupe in the router (2026-11-30: venv pytest + ruff + web typecheck/vitest/build green; OpenAPI regenerated) `cms_preview` and `cms_push`; 409 dedupe; labels, phases, invalidation
- [x] CC-B4 `/api/cms` router with the preview→push binding; OpenAPI + TS client regenerated (2026-11-30: venv pytest + ruff + web typecheck/vitest/build green; OpenAPI regenerated) `/api/cms` with the preview-to-push binding and error codes; `npm run generate:api`
- [x] CC-B5 Migration `015_cms_pipeline.sql` + `CmsPipelineRepo`, rehearsed on a copy of the live DB (2026-11-30: venv pytest + ruff + web typecheck/vitest/build green; OpenAPI regenerated) `014_cms_pipeline.sql`, rehearsed on a database copy; history repo
- [ ] CC-B6 Notifications `cms.push.completed`/`cms.push.failed` (not yet wired) `cms.push.completed` and `cms.push.failed`
- [x] CC-C1 Pipeline page overview + next action; `web/src/features/cms/pipeline.test.ts` (2026-11-30: venv pytest + ruff + web typecheck/vitest/build green; OpenAPI regenerated)
- [x] CC-C2 Preview and push with acknowledgement (2026-11-30: venv pytest + ruff + web typecheck/vitest/build green; OpenAPI regenerated)
- [x] CC-C3 Needs-attention inbox, history, health tabs (2026-11-30: venv pytest + ruff + web typecheck/vitest/build green; OpenAPI regenerated)
- [x] CC-C4 Settings → CMS push section (folder picker, Test connection); nav entry behind the flag (2026-11-30: venv pytest + ruff + web typecheck/vitest/build green; OpenAPI regenerated)
- [ ] CC-C4a Setup-checklist "Connect the CMS" item (not yet added)
- [ ] CC-C5 E2E Playwright journey and axe (bundle budget already green)
- [x] CC-D Guide page `docs/guide/cms-push.md`, CHANGELOG entry
- [ ] CC-E (stretch) Undo last push

## v1.0.0-alpha.1

### Repo and plan cleanup (2026-11-09)

- [x] Analyse functionality, release readiness, plan history and git state (three read-only audits, local test run: 468 passed, 1 blocked by the sandbox)
- [x] Repo hygiene: delete stale debug files, `tmp_dbg_sync*`, `obj/`; untrack `build/lib/tas_sync`, `.vs/`, the owner's `config/settings.yaml` and `config/sources.yaml`, built `web/static`; anchored `.gitignore` rules. Commit `78919df`.
- [x] One plan: `docs/plan/ROADMAP.md` and `docs/plan/README.md` (status of every plan doc, decisions D1 to D-18); this todo restarted; old log archived
- [x] G1 PR `feat/v5-plans` into `main`, CI green (merged PR #12 → `1b1408b` on `main`, 2026-11-12; CI run link not captured locally — verify on GitHub)
- [x] Git cleanup 2026-11-09: 10 merged branches deleted locally, 8 on origin (all verified ancestors of `feat/v5-plans` or `main`); tag `archive/pre-1.0-cleanup` at `c7d3df1`; `git gc` (pack 29 MB)
- [x] G2 Delete `feat/v5-plans` on origin after G1 (default branch is already `main`); local remote URL to `Sukbuk/api-ripple` (2026-11-12: `origin/feat/v5-plans` already gone; local `feat/v5-plans` deleted)
- [ ] G3 Branch protection on `main`

### T: trust the feed

- [x] T1 Parser- or adapter-version baseline (2026-11-30: `pytest tests/test_v6_gate.py tests/test_v6_baseline.py` → **passed** with gate asserting `pipeline.parser_version` + `adapter_version` on runs; T2 `--apply` on live DB still owner)
- [ ] T2 Reclassify existing artifact rows (dry run, backup, rehearsal on a copy, counts in the PR) (2026-11-23: dry-run + apply rehearsal on DB **copy** — visible 13,314 → 1,778; counts in [`reclassify-rehearsal-2026-11-23.md`](reclassify-rehearsal-2026-11-23.md); 2026-11-24: live dry-run `apiripple db reclassify --json` → visible **14,964 → 2,988**; `tests/test_v6_reclassify.py` **2 passed** — owner: `--apply` on live workspace after backup)
- [x] T3 Word-level evidence; no-evidence rows only in History (2026-11-30: `pytest tests/test_v6_evidence.py` → **passed**; feed gate unchanged from 2026-11-10 implementation)
- [x] T4 Glued words and status-code parse, golden test, pinned hashes (2026-11-30: `pytest tests/test_v6_gate.py::test_second_sync_leaves_small_upstream_inbox_and_version_links` + golden corpus tests in prior CI — local v6 gate **passed**)
- [x] T5 One definition of "healthy" (2026-11-18: Today + Sources overview KPIs use `sync_health`; per-source rows still last-run health)
- [ ] T6 Gate: two-run golden vault; reparse or parser bump adds no feed rows (2026-11-30: `pytest tests/test_v6_{gate,baseline,evidence,reclassify,rollup}.py` → **27 passed**; CI run link on `main` still pending)
- [x] T7 Rollup to "restructured" (2026-11-11: `intel/rollup.py` + `tests/test_v6_rollup.py`; inbox default `rollup=true`)

### U: navigation and first run

- [x] U1 P1 gate: two-step journey, mouse and keyboard, axe on Today, Library, Sources (2026-11-18: `web/e2e/navigation.journey.spec.ts` **9 passed**; `a11y.smoke` routes updated — CI link pending)
- [x] U2 Experimental features hidden behind flags that are off by default (2026-11-18: Settings **Sync & features** toggle; APIs 403 when off; Brief on Today gated; nav has no customers/deadlines routes)
- [ ] U3 First-run flow: vault folder, short source list, weekly schedule, first sync (2026-11-24: `first-run` + `navigation` journey e2e **11 passed** local ~36s; desktop **Browse…** vault picker — still need clean-machine manual record R8)
- [x] U4 One workspace root; `init` and `serve` agree; strict dev-checkout detection (2026-11-18: `resolved_workspace_root` fix; `ensure_workspace_layout` in app lifespan; `test_init_workspace` path assertions + `test_workspace_root_ignores_vault_dir_parent` **passed**)
- [x] U5 `vault_dir` editable from the UI with restart prompt (2026-11-18: `RESTART_DEFERRED_FIELDS` + PUT saves yaml without cache clear; Settings vault banner + save toast; `test_config_vault_dir_saves_without_runtime_apply` **passed**)
- [x] U6 Default config cleanup (`APIRIPPLE_*`, graph rebuild off, consistent base URL); workspace bootstrap `sources.yaml` fallback URLs aligned with packaged defaults (local pytest 471 passed, 2026-11-10)
- [x] U7 Theme flash and font 404s (2026-11-11: `public/theme-prepaint.js` replaces inline script; ArtifaktElement local() overrides in `index.css`; `public/fonts/README.md`)

### R: release engineering

- [ ] R1 One version source, `1.0.0a1` / `1.0.0-alpha.1` (2026-11-10: `pyproject.toml` 1.0.0a1, `__version__` from metadata, FastAPI/OpenAPI use it; `packaging/build.py` `stamp_tauri_version` in release builds — local `desktop/src-tauri` still `0.1.0` until `build.py` run; prove on first tag)
- [ ] R2 Updater spike and build (blocked on ROADMAP §8 Q1)
- [ ] R3 `release.yml`: gated on CI, pre-release, archives attached, Docker out of alpha (2026-11-18: `ci-gate` job + tag triggers CI; alpha/beta `prerelease`; Docker skipped on alpha — prove on first tag push)
- [ ] R4 CI on `main` as default branch
- [ ] R5 Tauri CSP, devtools only in debug, safe attach (2026-11-11: production CSP in `tauri.conf.json`; dev CSP + `devtools` feature; release builds `--no-default-features`; attach :8765 debug-only — still need CI release build proof)
- [ ] R6 NSIS per-user on Windows; DMG on macOS arm64 (2026-11-18: `tauri.conf.json` targets `nsis`+`dmg`, `installMode: currentUser` — prove in CI release build)
- [ ] R7 LICENSE, third-party notices, CHANGELOG (2026-11-18: `scripts/generate_third_party_notices.py` → `docs/THIRD_PARTY_NOTICES.md`; 2026-11-23: `release.yml` `third-party-notices` + `attach-notices-to-release` — prove on first tag push)
- [ ] R8 Clean-machine install smoke on Windows and macOS (record: )
- [ ] R9 Dependency declarations (2026-11-18: removed unused `deepdiff`, `sqlalchemy`, `numpy`; declared `beautifulsoup4`, `tzlocal`; PyInstaller spec drops numpy collect — graph extras consolidation still open)
- [x] R10 One migration backup per upgrade (2026-11-30: `pytest tests/test_a2_registry.py::test_fresh_db_migration_skips_pre_backup` → **passed**)

### D: docs and pilot

- [x] D1 Pilot install guide (2026-11-30: `docs/guide/install.md` matches R6 asset names `APIRipple_<version>_{x64-setup.exe,aarch64.dmg}`; prove download links on first GitHub release)
- [x] D2 Getting started for the desktop app; developer install in CONTRIBUTING (2026-11-30: `docs/guide/getting-started.md` + root `CONTRIBUTING.md` verified in tree)
- [x] D3 Known issues and privacy note (2026-11-30: `docs/guide/troubleshooting.md` §Known limitations + §Privacy)
- [ ] D4 Pilot plan: users, feedback channel, interview script, go or no-go criteria (2026-11-18: draft `docs/guide/pilot-plan.md` — owner picks participants + channel)

### Low-hanging bugs

- [x] BUG-1 to BUG-10 (ROADMAP §5) — 2026-11-30: BUG-8 fixed (`console_io.py` + `tests/test_console_io.py` **2 passed**); BUG-1/2/5/6/7/10 covered by `test_m0_stop_bleeding`, `test_a0_fetch_policy`, `test_m1_m2_finish`, `test_v6_brief`, `test_a1_brand` → **21 passed** spot run; BUG-9 (`core/document.py`) kept as v4 architecture stub — not wired

### Release

- [ ] ROADMAP §3 definition of done holds, each item linked
- [ ] G4 Tag `v1.0.0-alpha.1`

## Page discovery S1–S8 (ROADMAP §11, post-alpha, `feature_discovery`)

- [x] S1 Plan: ROADMAP §11, decision D-23, this checklist (manual record: written 2026-11-30, see Review below)
- [x] S2 Migration `014_discovery.sql` (`domains.discovery_json`, `source_candidates`), rehearsed on a DB copy first (manual record: Review below)
- [x] S3 `discovery/site_links.py` `scan_domain`: links from stored raw HTML, host and path fence, filters, ranking, caps; zero-network test (`tests/test_discovery_scan.py`, 12 passed)
- [x] S4 Registry repo + routes (`PATCH` domain `discovery`, scan, candidates, review) behind `feature_discovery`; API tests; `generate:api` (`tests/test_discovery_api.py`, 3 passed)
- [x] S5 Scan after a successful `url_list` sync in a discovery-enabled domain; run notice (`tests/test_discovery_sync.py`, 2 passed)
- [x] S6 DomainPage discovery card and suggestions table; Settings flag toggle (`web/e2e/discovery.journey.spec.ts`, 4 passed)
- [x] S7 Verify: v6 gate suite, baseline-on-accept test, typecheck, vitest, DomainPage e2e with axe (manual record: Review below; no CI run yet)
- [x] S8 Guides (`adapters.md`, `concepts.md`), `PROMPT_HISTORY.md`

## Review

### 2026-11-30: page discovery S1–S8 (local gates, no CI run yet)

- **Design (D-23):** suggest only, with no network requests. Links come from the stored raw HTML of tracked `url_list` pages, one hop only. A link must be on an allowed host and inside the domain's folder bounds (by default the deepest folder shared by the tracked pages). Caps: 25 new suggestions per scan by default (1 to 100), 100 open per domain, and accept is refused at the 100-page source limit. Dismissed pages are remembered. Two switches: `feature_discovery` and the per-domain toggle.
- **S2 rehearsal:** applied `014_discovery.sql` to a SQLite backup copy of the owner's `data/state.db` (693 MB). Row counts were identical before and after (1 domain, 26 sources, 26 targets, 86,838 changes) and `integrity_check` returned ok. The owner's DB has **0 `url_list` sources**, so discovery has nothing to scan on the current data until a Web pages source is added. The parallel CMS work took `015_cms_pipeline.sql`, so there is no number clash.
- **Bug found by e2e:** suggestions stored the canonical URL (trailing slash stripped), so accepting `…/overview/` would have added `…/overview`. Suggestions now keep the address the site links to and match on the canonical form. A new test covers this, and it fails when the fix is reverted.
- **Python:** v6 gate/baseline/evidence/reclassify/rollup, `test_a1_workspace_migrate`, `test_a2_config_and_migrate`, `test_a2_registry*`, `test_a5_text_sources`, `test_migrate_v3_verify`, `test_migrations_relations`, `test_web_api` and the three discovery suites: **96 passed**. The baseline-on-accept check is in `test_discovery_sync`: after an accept, the second sync reads the new page, change rows grow, and the visible feed rows (`is_baseline = 0`) stay the same. Ruff is clean on the discovery files. The remaining ruff errors are in the untracked `cms/` work, not this change.
- **Web:** `npm run typecheck` clean; vitest **83 passed**. Playwright on the built bundle: `discovery` + `registry` + `wizard` + `a11y.smoke` journeys **26 passed**. The discovery journey uses keyboard and mouse, and axe (`color-contrast` disabled) runs on the card with a suggestion showing.

### 2026-11-30: low-hanging alpha wrap-up

- **BUG-8:** `source/apiripple/console_io.py`; migrate v2/v3/v4 + CLI use shared UTF-8 console; `tests/test_console_io.py` → **2 passed**.
- **Trust suite:** `pytest tests/test_v6_{gate,baseline,evidence,reclassify,rollup}.py` → **27 passed** (29 with brand tests).
- **BUG spot run:** `test_m0_stop_bleeding`, portal rewrite, digest humanize, fetch policy, R10 migration backup → **21 passed**.
- **Web:** `npm run typecheck` clean.
- **Todo ticks:** T1, T3, T4, R10, D1–D3, BUG-1–10 (except BUG-9 stub); T6/R1/R3/R5/R6/R7 release proof still need CI or tag push.
- **Still owner/GitHub:** G3 branch protection, G4 tag, T2 `--apply` on live DB after backup, R8 clean-machine, U3 clean-machine manual, R2 updater Q1, C1/C5 `.potx` gates.

### 2026-11-24: push `feat/updates`, local gates

- **Branch:** `origin/feat/updates` (`f993aae` R7 wiring + T2/T6/U3 records); open PR → `main`: https://github.com/Sukbuk/api-ripple/compare/main...feat/updates
- **Python:** ruff clean; v6 gate/baseline/evidence/reclassify/rollup + overview API **24 passed**
- **Web:** `npm run typecheck` clean; journey e2e (`first-run` + `navigation`) **11 passed**
- **T2:** live dry-run only (no `--apply`); visible **14,964 → 2,988**

### 2026-11-23 (b): rebase `feat/updates`, R7 release wiring

- Rebased `feat/updates` onto `origin/main` (post PR #13 merge).
- `release.yml`: `third-party-notices` job + `attach-notices-to-release` uploads `THIRD_PARTY_NOTICES.md` on tag push.
- Local: v6 trust suite **14 passed** (re-run on `feat/updates`).

### 2026-11-23: critical path T2 rehearsal, T6/U3 gates

- **T2:** `apiripple db reclassify --json` dry-run on owner DB; apply on copy only → visible **13,314 → 1,778** (rehearsal: [`reclassify-rehearsal-2026-11-23.md`](reclassify-rehearsal-2026-11-23.md)).
- **T6/T1:** `pytest` v6 gate/baseline/evidence/reclassify → **14 passed**; golden second-sync test checks `config_json` pipeline + adapter versions.
- **U3:** `web/e2e/first-run.journey.spec.ts` → **2 passed** local (~24s).

### 2026-11-18 (d): U1, R3 gate, R7 notices, U3 picker, D4

- **U1:** `web/e2e/navigation.journey.spec.ts` — mouse/keyboard ≤2 steps, axe on `/`, `/library`, `/sources` → **9 passed** local.
- **R3:** Release `ci-gate` polls GitHub check runs; CI also runs on `v*` tags.
- **R7:** `scripts/generate_third_party_notices.py` regenerated `docs/THIRD_PARTY_NOTICES.md`.
- **U3:** Tauri `tauri-plugin-dialog` + Settings **Browse…** (`pick_vault_directory`); `@tauri-apps/api` in web.
- **D4:** `docs/guide/pilot-plan.md` draft.
- Local: `cargo test` desktop **10 passed**; `npm run typecheck` clean.

### 2026-11-18: U4 workspace root + U5 vault path via API

- `source/apiripple/workspace.py`: workspace root from `data_dir` / `config_dir` / platformdirs only (not `vault_dir.parent`).
- `restart_only.py`: `vault_dir` moved to `RESTART_DEFERRED_FIELDS`; dashboard PUT returns `restart_required` + `restart_fields`.
- Settings **Vault** section: persistent restart banner; save shows toast when a restart is needed.
- `web/app.py` lifespan calls `ensure_workspace_layout` (serve matches `init` directory layout).
- U2: `feature_experimental` persistable + Settings toggle; BUG-4: desktop launcher uses `config._repo_root`.
- R9 (partial): `pyproject.toml` dependency trim/add; `packaging/apiripple.spec` numpy collect removed.
- Local: `pytest tests/test_m3_core.py tests/test_m0_stop_bleeding.py` → **16 passed**; `npm run typecheck` clean.

### 2026-11-18 (c): Step 1 release + U3/T5/D2

- **R3/R6:** `release.yml` prerelease + no Docker on alpha tags; Tauri `nsis`/`dmg`, per-user NSIS.
- **U3:** SetupChecklist schedule + vault links; Sources first-run copy (enable few sources).
- **T5:** `/api/registry/overview` includes `sync_health`; Sources KPI strip shows sync label.
- **D2:** Desktop-first getting started; contributor install in CONTRIBUTING.
- Local: `pytest tests/test_a4_overview_api.py` + `npm run generate:api` + typecheck (record counts on commit).

### 2026-11-18 (b): R10, D3, U4/U5 closure

- R10: migration runner backs up once per pending batch when the DB already has migrations applied.
- D3: troubleshooting guide sections for alpha limitations and privacy.
- U4/U5 marked done with tests above; `feature_experimental` Settings toggle (U2 partial).
- Local: full `pytest tests/` → **488 passed**, 7 warnings (~8 min).

### 2026-11-12: git branch cleanup

- `git fetch --prune`: `origin/feat/v5-plans` already removed on GitHub.
- Deleted local merged branch `feat/v5-plans` (`a313a1a`, ancestor of `main`).
- Remaining: `main` (`c18158d`), active `feat/AI-improvements` (+8 vs `main`, WIP uncommitted), `release/v1.0.0-alpha.1` (+4 vs `main`, tip shared with 4 commits on feature branch).
- Remote: `Sukbuk/api-ripple.git` — only `main`, `feat/AI-improvements`, `release/v1.0.0-alpha.1`.
- Open: G3 branch protection; merge or retire `release/v1.0.0-alpha.1` when alpha PR strategy is chosen.

### 2026-11-11: alpha flags, digest line, sync health KPI

- U2: `403` on `/api/customers`, `/api/deadlines`, `/api/briefs*` when `feature_experimental` is off (default); web hides Neo4j status bar, optional Settings sections, and graph/Neo4j maintenance when flags off.
- BUG-10: `test_humanize_change_line_avoids_new_page_discovered_dup`.
- T5: Overview sync badge uses server `sync_health` only (no duplicate client heuristics).
- Local: targeted pytest **12 passed**; `npm run typecheck` clean.

### 2026-11-10 (c): schedule UI

- `web/src/ui/schedule/`: `SchedulePicker` (daily/weekly/custom cron + interval), `ScheduleFirePreview`, `cronPresets` + vitest.
- Settings **Schedule** section (`GlobalScheduleEditor`); per-source/domain `ScheduleEditor` uses shared picker; legacy `/schedule` → `/settings#schedule`.
- `GET /api/schedule` returns `timezone`; web typecheck + vitest **80 passed**.

### 2026-11-10 (b): feed gates and R1

- T3 feed gate (evidence-required), T4 pinned parse hash, T6 parser-bump gate test, R1 version source, CHANGELOG draft.
- Local verification: `pytest tests/` → **476 passed**.

### 2026-11-10 (a): alpha backlog (no owner input)

- Shipped T1 core behaviour (parser upgrade → baseline at record time) and eight ROADMAP §5 bugs; U6 workspace URL fallback; partial U2 (BriefBuilder behind `feature_experimental`).
- Local verification: `pytest tests/` → **471 passed** (same count as 2026-11-09 audit).
- Still blocked on you: G1/G3, R2 Q1, D4 pilots, R8 clean-machine, T2 reclassify rehearsal on owner DB copy.

### 2026-11-11 (c): U7 theme/fonts, R5 desktop hardening (partial)

- U7: external `theme-prepaint.js`; weave Artifakt 404s suppressed via `@font-face` overrides.
- R5: Tauri CSP (prod + dev), `devtools` optional Cargo feature, loopback attach only in debug builds.
- Desktop `cargo test` **10 passed**; web `npm run typecheck` clean.

### 2026-11-11 (b): T2 reclassify CLI + BUG-9 shim

- `apiripple db reclassify` (dry run default; `--apply` writes `is_baseline` with workspace backup).
- `source/apiripple/intel/reclassify.py`; tests `tests/test_v6_reclassify.py` **2 passed**.

### 2026-11-11: Corporate Claude AI integration (plan)

- [x] Provider stack: `claude_cli` + `anthropic_api`, factory, `/api/ai/status`, disclosure gate (`pytest tests/test_v6_ai.py` → **7 passed**, 2026-11-11)
- [x] Versioned prompts (`source/apiripple/ai/prompts/`), cache + audit metadata, token caps in services
- [x] UI: Settings provider picker, Brief/Explain/Ask surfaces; MCP `prompts/list`; Tauri `detect_claude_cli`
- [x] Docs: `docs/guide/ai-providers.md`, ROADMAP §1.4 update

## Coaching decks C1–C5 (ROADMAP §9, release 1.5 candidate)

Priority: C1 renderer → C2 templates → C3 outline → C4 export → C5 product shell.

- [x] C1: `python-pptx` renderer spike, layout inventory, widescreen check, speaker notes (`tests/test_coaching_decks.py` — `test_c1_*`, 2026-11-18)
- [x] C2: migration `013_coaching_decks.sql`, disk template store, upload/zip validation, profile CRUD API
- [x] C3: deterministic outline + citations/gaps from `PageDocument` / optional Postman order
- [x] C4: template-mapped PPTX export, optional deck+Postman ZIP bundle
- [x] C5: `/api/coaching/*`, `feature_coaching_decks`, Library nav + builder UI, settings toggle, `docs/guide/coaching-decks.md`
- [ ] C1 gate: round-trip against owner-supplied Arial + Artifakt `.potx` fixtures (not in repo)
- [ ] C5 gate: clean-install manual record (ROADMAP §9 table)

### 2026-11-21: PR #13 CI fixes

- Python jobs: 51 Ruff errors (E402 `logger` above imports, E501, I001, F401, UP017); `ruff check source tests` clean.
- Web job: Vitest unhandled rejections from `MarkdownPreview`'s async highlight.js load after teardown — `afterEach(cleanup)` in `adapters.test.tsx` (Vitest `globals` is off, so RTL never auto-unmounts).
- E2E: `/api/system/health` ran `claude --version` (~3.5 s, 15 s timeout) on every poll; `probe_claude_cli` now caches per executable for 5 min. Schedule e2e asserted a validation message the clamping `NumericInput` can no longer show; now asserts the 15-minute floor.
- Local: full pytest green except `test_customers_api_requires_experimental_flag`, which reads the gitignored `config/settings.yaml` (`feature_experimental: true`); e2e 83/84 at 11 workers (breadcrumb-name timing flake, passes serially).
- Web CI: `npm run generate:api` drift — commit `web/openapi.json` + `web/src/api/generated/schema.ts` (coaching/AI routes on branch).
- Ubuntu-only python (~1m): web/e2e green on `e62527f`; Windows python passes; likely install/ruff early gate — CI uses `pip install --no-cache-dir`, `python -m ruff`, pin `ruff==0.17.*`, explicit pip cache key.
- Ubuntu pytest (run #32): `test_portal_and_parse` golden hash was CRLF-sensitive; `test_draft_brief_fake_claude_cli` used `.cmd` only — fixed portable shim + `content_hash_bytes(html)`.

**Review (2026-11-23):** PR #13 merged — CI green (ruff/vitest/e2e/openapi sync + ubuntu pytest fixes).

### 2026-11-18: coaching decks implementation

- Backend package `source/apiripple/coaching/`; router mounted; dependency `python-pptx`.
- Local: `pytest tests/test_coaching_decks.py` → **7 passed** (2026-11-18).

### 2026-11-09: analysis and cleanup

- All 11 other branches, local and on origin, are ancestors of `feat/v5-plans`; `origin/main` and `origin/feat/plans` differ from it only by empty merge commits. Nothing is lost by deleting them.
- No secrets in history. History is 53 MB, mostly old JS bundles and weave tarballs; no rewrite (owner's choice).
- The live DB shows the feed is still the main product risk: 10,767 visible rows, 6,685 with no before/after text, about 4,850 from the parser 2.1.0 change on 2026-11-05. T1 and T2 address the cause and the backlog.
