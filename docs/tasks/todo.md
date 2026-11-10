# Tasks

Current plan: [`docs/plan/ROADMAP.md`](../plan/ROADMAP.md). IDs below match its sections. The log from 2026-10-07 to 2026-11-04 is in [`archive/todo-2026-10-07-to-2026-11-04.md`](archive/todo-2026-10-07-to-2026-11-04.md).

Rule: tick a box only with a CI run link or a written manual record next to it (lessons 2026-10-22).

## v1.0.0-alpha.1

### Repo and plan cleanup (2026-11-09)

- [x] Analyse functionality, release readiness, plan history and git state (three read-only audits, local test run: 468 passed, 1 blocked by the sandbox)
- [x] Repo hygiene: delete stale debug files, `tmp_dbg_sync*`, `obj/`; untrack `build/lib/tas_sync`, `.vs/`, the owner's `config/settings.yaml` and `config/sources.yaml`, built `web/static`; anchored `.gitignore` rules. Commit `78919df`.
- [x] One plan: `docs/plan/ROADMAP.md` and `docs/plan/README.md` (status of every plan doc, decisions D1 to D-18); this todo restarted; old log archived
- [ ] G1 PR `feat/v5-plans` into `main`, CI green (link: )
- [x] Git cleanup 2026-11-09: 10 merged branches deleted locally, 8 on origin (all verified ancestors of `feat/v5-plans` or `main`); tag `archive/pre-1.0-cleanup` at `c7d3df1`; `git gc` (pack 29 MB)
- [ ] G2 Delete `feat/v5-plans` on origin after G1 (default branch is already `main`); local remote URL to `Sukbuk/api-ripple`
- [ ] G3 Branch protection on `main`

### T: trust the feed

- [ ] T1 Parser- or adapter-version baseline
- [ ] T2 Reclassify existing artifact rows (dry run, backup, rehearsal on a copy, counts in the PR)
- [ ] T3 Word-level evidence; no-evidence rows only in History
- [ ] T4 Glued words and status-code parse, golden test, pinned hashes
- [ ] T5 One definition of "healthy"
- [ ] T6 Gate: two-run golden vault; reparse or parser bump adds no feed rows
- [ ] T7 Rollup to "restructured"

### U: navigation and first run

- [ ] U1 P1 gate: two-step journey, mouse and keyboard, axe on Today, Library, Sources
- [ ] U2 Experimental features hidden behind flags that are off by default
- [ ] U3 First-run flow: vault folder, short source list, weekly schedule, first sync
- [ ] U4 One workspace root; `init` and `serve` agree; strict dev-checkout detection
- [ ] U5 `vault_dir` editable from the UI with restart prompt
- [ ] U6 Default config cleanup (`APIRIPPLE_*`, graph rebuild off, consistent base URL); `APIRIPPLE_*` comment and `graph_rebuild_after_run: false` done 2026-11-09 (brand lint was red); base URL left
- [ ] U7 Theme flash and font 404s

### R: release engineering

- [ ] R1 One version source, `1.0.0a1` / `1.0.0-alpha.1`
- [ ] R2 Updater spike and build (blocked on ROADMAP §8 Q1)
- [ ] R3 `release.yml`: gated on CI, pre-release, archives attached, Docker out of alpha
- [ ] R4 CI on `main` as default branch
- [ ] R5 Tauri CSP, devtools only in debug, safe attach
- [ ] R6 NSIS per-user on Windows; DMG on macOS arm64
- [ ] R7 LICENSE, third-party notices, CHANGELOG
- [ ] R8 Clean-machine install smoke on Windows and macOS (record: )
- [ ] R9 Dependency declarations
- [ ] R10 One migration backup per upgrade

### D: docs and pilot

- [ ] D1 Pilot install guide
- [ ] D2 Getting started for the desktop app; developer install in CONTRIBUTING
- [ ] D3 Known issues and privacy note
- [ ] D4 Pilot plan: users, feedback channel, interview script, go or no-go criteria

### Low-hanging bugs

- [ ] BUG-1 to BUG-10 (ROADMAP §5)

### Release

- [ ] ROADMAP §3 definition of done holds, each item linked
- [ ] G4 Tag `v1.0.0-alpha.1`

## Review

### 2026-11-09: analysis and cleanup

- All 11 other branches, local and on origin, are ancestors of `feat/v5-plans`; `origin/main` and `origin/feat/plans` differ from it only by empty merge commits. Nothing is lost by deleting them.
- No secrets in history. History is 53 MB, mostly old JS bundles and weave tarballs; no rewrite (owner's choice).
- The live DB shows the feed is still the main product risk: 10,767 visible rows, 6,685 with no before/after text, about 4,850 from the parser 2.1.0 change on 2026-11-05. T1 and T2 address the cause and the backlog.
