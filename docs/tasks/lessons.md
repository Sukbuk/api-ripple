# Lessons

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
