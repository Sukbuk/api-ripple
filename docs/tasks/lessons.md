# Lessons

## 2026-11-09: untracking files broke CI on a clean checkout
- **Pattern:** the cleanup commit untracked the owner's `config/sources.yaml`. Locally every test still passed because the file stayed on disk, but `test_a2_registry.py` read it from the repo root, so all four CI python jobs failed. The same PR also showed OpenAPI drift from v6 routes added without regenerating the client (the 2026-10-31 lesson again).
- **Rule:** after untracking or deleting tracked files, run the suite in a fresh `git clone` (no ignored files) before pushing.
- **Rule:** tests read packaged defaults (`source/apiripple/defaults/`), never the repo-root `config/`.
- **Rule:** any change to a route or schema ends with `npm run generate:api` and a commit of `web/openapi.json` and `web/src/api/generated/`.
- **Pattern, same PR:** 21 commits of v6 UI work had never run e2e. Of the 28 failures, most were stale journeys, but two were real defects a user would hit: the Today feed toolbar was clipped so its buttons ignored mouse clicks, and the whole shell blanked while a lazy page loaded.
- **Pattern, same PR:** I dismissed `test_installed_wheel_seeds_workspace_outside_repo` (WinError 10106) as a sandbox limit and deselected it. It was a real failure on every OS: the test stripped the environment, and `init` never did what the test expected.
- **Rule:** never deselect or explain away a failing test without a run that proves the cause; a test that has never passed in CI is a bug until shown otherwise.
- **Rule:** in a multi-line workflow `run:` step, never `cd` without a subshell; use `npm --prefix` or `working-directory`. Reproduce a CI step by running its lines exactly as written, from the repo root.
- **Rule:** run `npm run test:e2e` locally before pushing UI work, and never let a feature branch go more than a few commits without a PR, so CI runs.

## 2026-11-03 — Tauri sidecar missed READY for ~45s because Python stdout was block-buffered
- **Pattern:** The desktop shell reads `APIRIPPLE_READY port=N` from the sidecar's piped stdout. Without `PYTHONUNBUFFERED=1` / `python -u`, the READY line stayed in a full buffer until flush, so `wait_for_ready` hit its 45s timeout and the splash looked frozen.
- **Rule:** any Python sidecar spawned with piped stdout must run unbuffered (`-u` + `PYTHONUNBUFFERED=1`).

## 2026-11-04 — Desktop froze on startup: the nav guard blocked the app's own splash page
- **Pattern:** the `nav-guard` plugin allowed only `http://127.0.0.1:*`/`localhost:*`. On Windows the splash is served from `http://tauri.localhost/`, so the very first navigation was rejected and the guard called the system opener (ShellExecute) synchronously inside WebView2's NavigationStarting handler on the UI thread. The window went "Not responding" within 2s, with or without the Python sidecar. A previous session misread this as a threading problem and added `run_on_main_thread`, events, skip-nav and attach-wait flags; none of them touched the cause.
- **Rule:** a navigation allowlist must include the app's own origin (`http(s)://tauri.localhost`, `tauri://localhost`), matched by parsed host, not prefix.
- **Rule:** never block inside a webview callback (navigation, menu, tray, sync `#[tauri::command]`): spawn a thread or use an `async` command. `window.navigate()`/`eval()` from a worker thread are safe; Tauri dispatches them.
- **Rule:** to diagnose a hung shell, isolate first: run against a trivial `python -m http.server` with `APIRIPPLE_DESKTOP_URL`, check `(Get-Process apiripple-desktop).Responding`, and read the page via WebView2 CDP (`WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=--remote-debugging-port=9333`). Don't add flags until one isolating run shows which layer is at fault.
- **Rule:** a probe of a port nobody listens on must fail in milliseconds (TCP connect before HTTP).

## 2026-11-04 — The self-contained build had never produced a working backend
- **Pattern:** `apiripple.spec` resolved the repo root two levels above `packaging/` (`SPECPATH` is already the spec's directory), and uvicorn loads `"apiripple.web.app"` by string, so PyInstaller dropped it. The frozen smoke would have caught both, but the release build was never run locally.
- **Rule:** before calling the desktop build done, run `python packaging/build.py --flavor window` end to end and launch the installed app, not just `target/debug`.

## 2026-11-01: a running app applied a draft migration to the real database
- **Pattern:** the owner's live app runs from this checkout, so a new file in `store/migrations/` was applied to `data/state.db` within minutes, before the rehearsal on a copy had finished. Editing it afterwards would have raised `MigrationChecksumError` and stopped the app from starting.
- **Rule:** treat a new migration file as already live. Rehearse the SQL from a scratch path outside `store/migrations/` first, and only then add the numbered file.
- **Rule:** never edit an applied migration. Restore it byte-for-byte (compare the recorded checksum) and put changes in the next number.
- **Rule:** a rehearsal on a copy found what unit tests could not (the legacy first-sync rows had fingerprints, so the first rule missed them). Keep rehearsing on real data shape.

## 2026-10-31 — Three defects found while building the Postman builder (A9)
- **Pattern:** (1) FastAPI's default 422 body echoes every submitted value, so a secret typed into a rejected form came straight back in the response (found by a test that sent `client_secret=hunter2`). (2) `Parameter` and `HttpEndpoint` are hashed by dumping the whole model, so a new field with a default would have changed every stored page's hash and written a change row for each. (3) weave `FormControl` does not link its label to the child input, so new text boxes had no accessible name until `htmlFor` plus `id` were set.
- **Rule:** the validation handler drops `input`, `ctx` and `url` from errors; any new error path must not echo user input.
- **Rule:** before adding a field to a model that feeds a hash, find every hashing site (`grep model_dump`), keep the new field out of them, and pin the hashes recorded on `main` in a test (`tests/test_a9_postman.py::PINNED`).
- **Rule:** every form input gets `htmlFor` and `id` (or an `aria-label`), and a browser journey asserts axe with the project's own call (`disableRules(["color-contrast"])`, zero violations), not a stricter tag set that fails on shell parts.

## 2026-10-22 — CSP `default-src 'self'` broke CodeMirror layout
- **Pattern:** `SecurityHeadersMiddleware` set only `default-src 'self'`, so browsers blocked CodeMirror's `style-mod` injected `<style>` tags. The vault edit view showed line numbers stacked in a column with document text displaced below.
- **Rule:** CSP must include `style-src 'self' 'unsafe-inline'` (or ship equivalent layout CSS from `'self'` files). After adding headers, smoke-test CodeMirror and any library that injects runtime styles.

## 2026-10-22 — "Done" boxes ticked without proof, again (v3 audit)
- **Pattern:** twelve v2 items were ticked done, but the code or data showed otherwise: generated client, CI, untracked bundle, core-without-graph, note index, axe gate, Changes pagination, and others (`docs/plan/v3/20-assessment.md` §4). CI only triggered on `main`, so nothing ever ran. The e2e suite passed while every dialog rejected mouse clicks.
- **Rule:** tick a box only with a link to a CI run where that item's Verify check passed. A checkbox without a link stays open.
- **Rule:** before trusting a gate, prove it can fail. Break the thing deliberately once (e.g. a console error, an axe violation, a dialog click) and confirm CI goes red.
- **Rule:** e2e drives UI with the **mouse** as well as the keyboard; keyboard-only tests hid an overlay stacking bug.

## 2026-10-22 — Recovery tools must be rehearsed on a copy first
- **Pattern:** `reparse`, the documented fix for empty notes, forked 560 page identities, recorded 56k noise changes and left its run `running` when tried on a sandbox copy of the real DB (PIPE-1).
- **Rule:** any bulk data operation (reparse, migrate, adopt, reindex) needs a `--dry-run` with counts, an automatic backup, and a rehearsal on a copy of real data, with before/after counts recorded in the PR, before it touches the owner's data.

## 2026-10-22 — Tests and audits must not be able to reach real data
- **Pattern:** tests load the repo `.env` and `config/settings.yaml` (whose `vault_dir` points at the real vault), conftest disables path checks, routers keep their own imported `get_settings`, and Playwright defaults to the live `:8765` server. A sandboxed audit probe resolved a DELETE to the real vault path; it returned 404 and nothing changed.
- **Rule:** one autouse workspace fixture sets every path, disables dotenv, and clears every settings cache. Routers get settings via DI. e2e starts its own seeded server and refuses `:8765`.

## 2026-10-19 — Unanchored `vault/` in .gitignore hid frontend Vault feature
- **Pattern:** `.gitignore` contained unanchored `vault/`, which matched `web/src/features/vault/`; the entire Vault workspace shipped only on local disks and never entered git despite a "V0–V1 implemented" commit.
- **Rule:** Ignore the data vault with anchored `/vault/` only; never use bare `vault/` in repo-root ignore files. After ignore changes, `git check-ignore -v` on critical source paths before marking UI phases done.

## 2026-10-16 — Vault browser UI lockup
- **Pattern:** Lazy `tree?depth=2` pulled nested subtrees; SDK folders can list 300+ `.md` siblings; filter cloned the whole in-memory tree on every keystroke → main thread freeze.
- **Rule:** Lazy-load with `depth=1`, dedupe in-flight folder fetches, defer filter input, cap folder children (API + UI), use Quick Open for large folders.

## 2026-10-16 — Vault APS tree looked dead / notes not clickable
- **Pattern:** Root `GET /api/vault/tree?depth=2` lists API folders but not their notes (depth budget). Folders had `children: []` in the UI, so TreeView showed no chevrons and note clicks never fired.
- **Rule:** Lazy-load `GET /api/vault/tree?path=<folder>&depth=2` on expand/select; empty `children: []` does **not** show chevrons in weave `TreeView` (needs `children.length > 0`); use a disabled placeholder child in the adapter or fetch before expand; open `.md` paths only via `/api/vault/file`.

## 2026-10-21 — Resizable panels inside `<>...</>` did not resize or persist
- **Pattern:** Graph and Vault wrap optional side columns in fragments (`{open ? <> <Panel/> <Handle/> </> : null}`). `ResizablePanelGroup` only flattened top-level children, so it saw one center panel; side panels rendered without flex indices and drag math used `sizes.length === 1`.
- **Rule:** Flatten `Fragment` children when building panel/handle lists; assign stable keys (`panel-0`, `handle-0`); on drag end call `onLayout` → Zustand persist (`tas-graph-view-v1`, `tas-shell-ui-v2`).

## 2026-10-21 — TreeView indent lost in app Tailwind build
- **Pattern:** weave `TreeView` nests with `p-0` + `pl-[var(--treeview-indent)]`, but the app's Tailwind v4 bundle emitted `.p-0` after `.pl-*`, zeroing nested indent in Filters and Vault trees.
- **Rule:** Add `@source` for weave-shadcn in `index.css` and/or a scoped `[role="tree"] [role="group"] { padding-left: var(--treeview-indent); }` fallback; verify nested padding in the browser, not only in Storybook/vendor CSS.

## 2026-10-16 — Vault UI 404 on folders after successful sync
- **Pattern:** Sync wrote thousands of notes under `vault/APS/…`, but the workspace called `GET /api/vault/file` for folder paths (`APS`, `APS/Parameters API`). That endpoint only serves files → 404 while the tree API returned 200.
- **Rule:** Open notes only when `kind !== "folder"` (or path ends in `.md` for deep paths outside the tree depth). Folders are for tree navigation, not file fetch.

## 2026-10-16 — page_registry UNIQUE(page_key) during sync
- **Pattern:** `page_id` (URL chain) and `page_key` (CDN hash) diverge after migration or TOC changes; lookup by `page_id` only caused duplicate `INSERT`s. Duplicate TOC nodes and duplicate `page_id`s without `assign_page_ids` made `UPDATE page_key` collide.
- **Rule:** resolve `page_registry` by `page_key` first; upsert with `IntegrityError` retry; dedupe discovered pages by `(source_id, cdn_source)`; use `assign_page_ids` before sync/reparse.

## 2026-10-14 — P0–P5 shipped "done" while the product was broken
- **Pattern:** phases were marked complete from plan checklists and unit tests; the vault and UI were never exercised end to end (second sync emptied 70% of notes; every route crashed).
- **Rule:** a phase is done only when (1) a two-run golden vault test passes and (2) a Playwright smoke loads every route with no console errors. Inspect real output files, not just test counts.
- **Rule:** never type a dependency as `any` (`declare module`) or return untyped `dict`s across the API seam — contract drift (`completed` vs `success`) hides there.
- **Rule:** a "fix" that re-renders from a lossy snapshot is not a fix; check what the snapshot omits.
- **Rule:** destructive filesystem operations (`rmtree`) must be scoped to what the current run owns and covers.

## 2026-10-29: a liveness check that fails closed on one platform turned every lock off
- **Pattern:** `sync_lock._pid_alive` used `os.kill(pid, 0)`. On Windows that raises `WinError 87` for any process that is not our child, so every other process looked dead. A second sync, a second scheduler and the new per-source locks would all have "succeeded" across processes, and the unit tests passed because they only used fake pids or a child process.
- **Rule:** a cross-process guard needs a test against a process that is not a child (spawn a grandchild with its own null streams) and a smoke with two real processes, on the platform the user runs.
- **Rule:** when a helper maps "error" to "not alive", the error branch is the one to test first.
- **Rule:** after deleting a function in a refactor, run ruff for `F821` (undefined name) as well as the tests. `refresh_toc_page` was removed but still called on the 404 path, which no test reached.

## Rehearse an auto-applied migration on a copy of the live DB first

Migrations here are applied by the live app on start, so a new file reaches the owner's real database
the next time they run. Before adding `015_cms_pipeline.sql`, it was applied to a *copy* of the live
`state.db` to prove it applies cleanly, is idempotent on a second run, and that the repo round-trips.
Only additive `CREATE TABLE` statements, never an edit to an existing migration (checksums are locked).

## The venv is the difference between "specified" and "verified"

tas-sync ships a `.venv` with pytest and the web `node_modules`. Running `./.venv/Scripts/python.exe -m
pytest` and `npm run typecheck/test/build` turned a plan into checked code: the subprocess runner, the
settings validator, the routes, and the migration were each proven before moving on. A route or schema
change must end with `npm run generate:api` or CI's drift check fails — regenerate `web/openapi.json`
and `web/src/api/generated/` in the same change.

## No streaming subprocess pattern existed; build one deliberately

The codebase only had `subprocess.run` (capture at the end). Streaming a child's output to a job
reporter needs `Popen` plus a reader thread and a queue, and cancellation needs a process-tree kill
(`taskkill /T` on Windows, `killpg` on POSIX), because killing only the shell leaves Node running.
