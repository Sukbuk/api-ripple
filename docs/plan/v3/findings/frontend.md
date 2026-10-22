# Findings — Frontend architecture & code

> Source: v3 audit, 2026-10-21, commit a7645a7 (branch feat/graph-update); file:line refer to that commit.

**Scope:** `web/src/**`, `web/vite.config.ts`, `web/tsconfig*.json`, `web/playwright.config.ts`, `web/e2e/**`, `web/scripts/**`, `web/openapi.json`, `web/src/api/generated/**`, plus plan docs 03, 12, 16 and 17.

**Severity scale:** Critical = data loss, security exposure or core broken. High = major feature broken or production blocker. Medium = degraded, with a workaround. Low = polish.

**How the audit got its evidence:**
- Ran `npm run typecheck` (clean, 16.7 s) and `npx vitest run` (35 passed, 22.9 s).
- Ran a production build outside the repo (`npx vite build --outDir <tmp>`). Don't use `npm run build` for audits: it rewrites the tracked `web/index.html` and empties the server's static dir.
- Diffed the live-app OpenAPI against `web/openapi.json`, and ran knip read-only.
- Wrote scratch Vitest/jsdom probes and a scratch highlight.js benchmark.
- Vault stats: 6,328 notes; 6,292 wikilinks, all in 27 MOC files; about 3,000 bare code fences vs 6 with a language; largest note 394 KB.

## Summary

- **The gates are green but blind.** Typecheck is clean (`strict`, zero `any`) and Vitest passes 35/35 in 15 files. But the tests cover only helpers, so every defect below passes them.
- **FE-1 (Critical):** switching between cached tabs writes note B's text into note A's draft, and saving overwrites the note on disk.
- **FE-2:** protected ranges are frozen at mount. After a frontmatter edit, the `tas-sync:end` marker becomes editable, and reload/conflict-reload are silently rejected.
- **FE-3:** Settings renders endlessly (15,359 renders in 0.6 s).
- **FE-4:** `manualChunks` preloads ~2.9 MB raw / ~909 KB gzip on every route (budget: 400 KB gzip).
- **FE-5:** `highlightAuto` on unlabeled fences takes 944 ms on one real note.
- **FE-6/FE-14:** Changes shows at most 40 rows, the diff isn't tied to the selected change, and there's no real diff viewer.
- **FE-7:** 0/48 operations have typed responses, the spec is stale, and the frontend and backend disagree in four places.
- **FE-8/FE-18:** core flows are mouse-only, and `?` can't be typed in the editor.
- **Plan drift:** many items in docs 12/16/17 are ticked as done but aren't implemented (see the matrix).

## Bundle report

Built with vite 6.4.4 (2,074 modules, 29.5 s). "First paint" means the chunk is listed in the entry `index.html`, so every route downloads it.

| Chunk | Raw KB | Gzip KB | First paint? | Should load on | Note |
|---|---:|---:|:---:|---|---|
| `index` (entry) | 30.5 | 10.3 | yes | all | statically imports `page-vault` and `page-graph` (bug) |
| `vendor-react` | 143.4 | 46.0 | yes | all | |
| `weave` | 882.8 | 257.6 | yes | all | one chunk; check tree-shaking |
| `vendor-query` / `vendor-router` | 40.7 / 21.1 | 12.1 / 7.9 | yes | all | |
| **`markdown`** | **1,125.0** | **372.3** | **wrongly** | vault preview, changes | markdown-it, DOMPurify and full highlight.js (the dynamic import got collapsed into it) |
| **`page-vault`** | 48.8 | 16.9 | **wrongly** | `/vault` | absorbs `vaultTabsStore`, which the shell's Quick Open uses |
| **`cytoscape`** | **567.2** | **176.3** | **wrongly** | `/graph` | cytoscape and fcose |
| **`page-graph`** | 28.6 | 9.8 | **wrongly** | `/graph` | absorbs `shellUiStore` and `Resizable` |
| `codemirror` | 533.9 | 184.7 | no | Vault Edit | correctly lazy |
| `schemas` / `SchedulePage` | 87.3 / 35.1 | 25.0 / 12.9 | no | Schedule, Sources | zod v4 / react-hook-form |
| other pages | 1.4–10.0 | 0.7–3.4 | no | own route | |
| CSS: weave / index / page-vault | 130.9 / 91.2 / 3.5 | 18.6 / 14.9 / 1.3 | yes | all / all / vault | |

- JS before any route renders is about 2,888 KB raw / 909 KB gzip, on every route. Vault Edit adds 185 KB gzip.
- After the FE-4 fix, expect about 1,119 KB raw / 334 KB gzip, mostly weave.
- `mermaid` is a dependency but is never imported.
- Build warnings: unresolved `/fonts/ArtifaktElement-*` (FE-19), and harmless zod `@__PURE__` notices.

## Index

| ID | Severity | Title | Effort | Verified |
|---|---|---|---|---|
| FE-1 | Critical | Vault editor writes one note's content into another's draft | S | ✓ |
| FE-2 | High | Protected ranges frozen at mount, drift, block reloads | M | ✓ |
| FE-3 | High | Settings endless render loop (`useDirtyGuard`) | S | ✓ |
| FE-4 | High | `manualChunks` eagerly loads markdown/cytoscape/vault/graph | S–M | ✓ |
| FE-5 | High | `highlightAuto` blocks main thread ~1 s, mis-highlights JSON | S | ✓ |
| FE-6 | High | Changes: no pagination, diff not tied to selection, history spam | M | ✓ |
| FE-7 | High | No typed API seam; stale OpenAPI; four contract mismatches | L | ✓ |
| FE-8 | High | Keyboard / screen-reader access broken on core flows | M | ✓ |
| FE-9 | High | Gates miss real bugs; e2e hits the live server and mutates the vault | M–L | ✓ |
| FE-10 | Medium | Vault tree stale after sync/CRUD | S–M | — |
| FE-11 | Medium | Vault CRUD / editing UX gaps and bugs | M | — |
| FE-12 | Medium | Ad hoc query keys, invalidation, polling | M | — |
| FE-13 | Medium | Session/SSE robustness | M | — |
| FE-14 | Medium | Diff viewer is not a diff viewer | M | — |
| FE-15 | Medium | Dead or misleading settings and forms | M | — |
| FE-16 | Medium | Feature-flag leaks; fragmented IA/search | M | — |
| FE-17 | Medium | God components, render hot paths | M–L | — |
| FE-18 | Medium | Global shortcuts swallow input; help is wrong | S–M | — |
| FE-19 | Medium | Missing fonts → 404s and console errors | S | — |
| FE-20 | Medium | Digest export bypasses auth, exports one run | S | — |
| FE-21 | Medium | Graph explorer loses mental map; dead ends | M | — |
| FE-22 | Medium | Overview/onboarding doesn't guide new users | M | — |
| FE-23 | Low | No lint/format; dead code and deps | S | — |
| FE-24 | Low | weave-shadcn under-used and duplicated | M | — |
| FE-25 | Low | i18n and time formatting | S–M | — |
| FE-26 | Low | Preview fidelity vs Obsidian | S–M | — |
| FE-27 | Low | Miscellaneous polish | S | — |

Effort: S ≤ ½ d, M 1–2 d, L 3–5 d, XL > 5 d.

## Critical and High

### FE-1 [Critical] Vault editor writes one note's content into another note's draft

Verified ✓ (`CmMarkdownEditor.tsx:77-101`, `VaultWorkspacePage.tsx:710-728`, `StateBoundary.tsx:33-41`).

**Evidence**
- `web/src/ui/adapters/CmMarkdownEditor.tsx:77-101` builds the `EditorView` once (`useEffect(…, [])`). Its `updateListener` calls the first render's `onChange`, and nothing (ref or `Compartment`) updates it.
- `features/vault/VaultWorkspacePage.tsx:710-718, 721-728` renders `<MarkdownEditor>` without `key={filePath}`. Its `onChange` closes over `filePath`.
- `components/StateBoundary.tsx:33-41` unmounts children only while `isLoading`, which only happens for uncached files. So a cached tab reuses the same editor.
- The value sync at `:103-112` dispatches the new doc, which is reported through the old callback.
- Scratch probe: re-rendering with `value="note B"` and `onChangeB` called `onChangeA(["note B"])`. `onChangeB` was never called.

**Impact**
- Repro: open user note A, then note B, then click back to A's (cached) tab.
- B's draft becomes A's content and B shows "•". Typing in A updates B, and A stays "clean".
- Saving B (button or Ctrl+S) **overwrites B on disk with A's content**. This silently corrupts user notes in normal multi-tab use.

**Root cause:** An uncontrolled imperative editor sits behind a controlled API without the ref pattern. The editor has no `key`, and there's no `react-hooks/exhaustive-deps` lint.

**Fix**
1. Add `const onChangeRef = useRef(onChange); onChangeRef.current = onChange;` and call `onChangeRef.current(...)` from the listener.
2. Tag programmatic syncs with an `Annotation` (`externalSync.of(true)`) and skip `onChange` for them.
3. Add `key={filePath}` on the editor. This also resets undo history per note.
4. Add a regression test: two notes, a tab switch, drafts unchanged.

**Verify**
- The probe flips: `onChangeB` is called, and an external sync fires no callback.
- An RTL + MSW test passes: open A, open B, back to A, then `vaultDraftsStore.byPath[B].draft === B`.

### FE-2 [High] Protected-region read-only ranges are frozen at mount, drift after edits, and block programmatic reloads

Verified ✓ (`CmMarkdownEditor.tsx:26-37,91-93,103-112`; `VaultWorkspacePage.tsx:464-470,515-518,641-650`).

**Evidence**
- `CmMarkdownEditor.tsx:26-37` puts a `changeFilter` over the `ranges` captured at mount (`:91-93`). The ranges are never mapped through edits or reconfigured.
- `:103-112` replaces the whole doc. That change overlaps the protected range, so the filter returns `false` and **the update is discarded**.
- Probe 2: an external reload with new generated text plus a user edit left the old text in place, with 0 `onChange` calls.
- Probe 3b: after inserting a frontmatter property (allowed), it deleted the `<!-- tas-sync:end -->` marker and replaced `GEN` with `HACKED`. Meanwhile an edit inside the user's own frontmatter was blocked.
- `VaultWorkspacePage.tsx:464-470` passes the server's `generated_range` offsets once.

**Impact**
- (a) Users can delete markers and edit generated text. At best, save returns a 422 (if the server re-validates). At worst, a broken note structure is written.
- (b) Reload (disk-changed banner, `:641-650`) and ConflictDialog reload (`:515-518`) look like they worked, but the editor keeps the stale text. The next keystroke pushes it into the draft, and saving overwrites the newer disk content.

**Root cause:** Absolute offsets are treated as stable, and the filter also applies to the component's own syncs.

**Fix**
- Keep the ranges in a `StateField` and map them (`range.map(tr.changes)`). Better: derive them from the markers on every transaction.
- Dispatch external syncs with `filter: false` plus the FE-1 annotation.
- Reconfigure through a `Compartment` when `readOnlyRanges` or `readOnly` change.
- Add a lock gutter and tooltip (doc 12 §3).

**Verify**
- Probe 3b can no longer delete the marker.
- Probe 2 shows the reloaded text.
- A Vitest table covers edits before, inside, after and on the region boundaries.

### FE-3 [High] Settings page enters an endless render loop (`useDirtyGuard` with a per-render baseline object)

Verified ✓ (`SettingsPage.tsx:47-58`; `useDirtyGuard.ts:8-10`; `routes.smoke.spec.ts:30-31`).

**Evidence**
- `features/settings/SettingsPage.tsx:47-58` builds `serverBaseline` as a fresh object on every render.
- `hooks/useDirtyGuard.ts:8-10` runs `useEffect(() => setSavedBaseline(baseline), [baseline])`, so it sets state after every render.
- Scratch probe: after one external re-render, it counted **4,411 renders at 300 ms and 15,359 at 600 ms**, with React's dev warning "Maximum update depth exceeded".

**Impact**
- The page renders nonstop while Settings is open, burning CPU and lagging input.
- `markSaved` is undone at once, so the dirty bar flickers back after Save.
- Production React suppresses the warning, so `routes.smoke.spec.ts:30-31` can't catch it.

**Root cause:** The effect depends on a literal object by reference, and there's no `react-hooks` lint.

**Fix**
- Derive the baseline with `useMemo` from `data`, or drop the state (`dirty = !isEqual(baselineFromQuery, form)`) and keep the saved snapshot in a ref.
- Add a render-count test.

**Verify:** The render count stays ≤ 3, and Playwright Settings shows no CPU spike (sample a `performance.now()` loop).

### FE-4 [High] Function-form `manualChunks` makes every route eagerly load markdown/highlight.js, cytoscape, vault, and graph chunks

Verified ✓ (`vite.config.ts:19-39`, the `manualChunks` body; the shipped `source/tas_sync/web/static/index.html` modulepreloads all four chunks).

**Evidence**
- `web/vite.config.ts:15-37` sends any id containing `/features/graph/` or `/features/vault/` to page chunks, and `highlight.js` to `markdown`.
- The built entry modulepreloads all four chunks and imports from `page-vault`/`page-graph`.
- `page-graph` contains `tas-shell-ui-v2`, `tas-resizable-panel-v1` and `tas-vault-tabs-v1`, so the shell's stores were absorbed into it.
- `MarkdownPreview.tsx:26-29` dynamically imports full `highlight.js` (~190 languages), but the import gets merged into the static `markdown` chunk.
- The comment at `Resizable.tsx:59` ("Survives duplicate module instances in split chunks") is a symptom of the same problem.

**Impact:** About 909 KB gzip loads before any route, against budgets of 400 KB gzip (doc 12 §9) and `/vault` ≤ 250 KB gzip (doc 16 V4). Every page loads slowly and pays parse cost for libraries it doesn't use.

**Root cause:** Rollup's function-form `manualChunks` pulls unassigned dependencies into the first manual chunk that reaches them. App code shouldn't be manually chunked.

**Fix**
- Drop all app-code rules. Keep only vendor rules, or remove them all and let `lazy()` split.
- Use `highlight.js/lib/core` and register about 8 languages lazily: json, bash, http, xml, javascript, typescript, csharp, python.
- Lazy-load `MarkdownPreview` in Vault and Changes.
- Add a CI bundle budget (`size-limit`, or a script over the Vite manifest).

**Verify:** The entry preloads only react, router, query, weave and the entry itself. Route chunks load on navigation, and the budget check passes.

### FE-5 [High] Opening notes blocks the main thread for up to ~1 s and mis-highlights JSON (`highlightAuto` on unlabeled fences)

Verified ✓ (`MarkdownPreview.tsx:88-91`: no language or an unknown one falls through to `hljs.highlightAuto(code)`). The timings come from the audit's benchmark and weren't re-run.

**Evidence**
- `MarkdownPreview.tsx:82-99` auto-detects on every fence without a language. There are about 3,000 of these vs 6 with a language.
- Scratch benchmark on real notes:
  - `GET Get Folder Contents.md` (126 KB, 2 blocks): **944 ms**, detected as livescript/clojure. With `json`: **5 ms**.
  - `POST Advanced Search.md`: 185 ms (rust/clojure). With `json`: 2 ms.
- Split mode re-highlights on every keystroke (FE-17).

**Impact:** Large notes freeze on open (the budget is "open note ≤ 300 ms", doc 12 §9), and every JSON sample gets the wrong colours.

**Root cause:** The backend renderer omits fence languages, and the frontend auto-detects across every grammar.

**Fix**
- Never auto-detect with the full grammar set. Treat unlabeled fences as plaintext, or use a cheap heuristic:
  - leading `{` or `[` that passes `JSON.parse` → json
  - starts with `curl ` → bash
  - starts with `<` → xml
- Highlight in `requestIdleCallback` or a worker after first paint.
- Backend: emit `json`/`http`/`bash` fence languages (doc 11 §3).

**Verify:** The benchmark takes < 20 ms per note, and Playwright "open largest note" finishes in < 300 ms.

### FE-6 [High] Changes page: no pagination (40 rows max), diff not tied to the selected change, filters push a history entry per keystroke

Verified ✓ (`ChangesPage.tsx:40,74,137,145-146,156,351`).

**Evidence**
- `features/changes/ChangesPage.tsx:74` reads `offset`, but nothing sets it and there's no pager. Only 40 rows are reachable, and weave `Pagination` goes unused.
- `:136-149`: the diff is always `list[1] → list[0]` (the latest two versions), and its query key ignores the selected change and run.
- `:123-134`: semantic items come only from the current 40 rows.
- `:151-157`: `setParams` pushes a history entry per keystroke, so Back steps through each typed character.
- `:351` shows "Loading versions…" forever when a page has fewer than 2 versions.
- `:229-242`: categories omit `status`, `sample` and `sdk` (doc 11 §4).
- There's no source-filter UI, although the URL supports `source`. Rows are mouse-only (FE-8).

**Impact:** "Know what changed" (doc 12 §1) is truncated and can show a diff that doesn't belong to the selected change. "All runs" is unusable past 40 items.

**Root cause:** The R7 rebuild dropped P4's pagination, and the API doesn't expose `from_version_id`/`to_version_id`.

**Fix**
- Group server-side and add weave `Pagination` (or a virtual list).
- Backend: add `from_version`/`to_version` to `ChangeRecord`, and key the diff query on them.
- Use `setSearchParams(next, { replace: true })` with a 300 ms debounce.
- Add source, event and origin filters (hide `origin=tool` by default, doc 12 §4), and an empty state for pages with only one version.

**Verify:** Playwright with more than 100 seeded changes pages through all of them, and a change from run N shows run N's diff.

### FE-7 [High] No typed API seam; stale OpenAPI; four live FE/BE contract mismatches

Verified ✓ (`openapi.json`: 48 ops, 9 schemas, 0 `$ref` responses, `/api/vault/file` get/put only; `models.ts:1`; `sourceSchema.ts:7` vs `sources_router.py:16`; `web/src/jobs/jobLabels.ts:32`; `web/src/components/JobDetailSheet.tsx:127-129` vs `ChangesPage.tsx:67-74`; `OverviewPage.tsx:120`; `client.ts:102`). The live-spec diff and the ~35 cast count weren't re-counted.

**Evidence**
- `web/openapi.json`: **0 of 48** operations have a component-schema response. All are untyped `dict`s; the 9 component schemas are request bodies only.
- The live app has 56 operations vs 48 in the spec. Missing:
  - `DELETE`, `PATCH` and `POST /api/vault/file`
  - `POST` and `DELETE /api/vault/folder`
  - `GET /api/vault/backlinks` and `GET /api/vault/resolve`
  - `POST /api/vault/trash/restore`
- The CI drift check (`.github/workflows/ci.yml`) would fail, but CI only runs for `main/master` pushes and PRs.
- Plugin routes (`/api/graph*`, `/api/ontology*`, `/api/cypher`) are missing from both specs.
- `api/generated/models.ts` is hand-maintained, and `generate:api` only dumps JSON.
- About 35 call sites cast inline (`api<{…}>`). Examples: `OverviewPage.tsx:88-98,102,114`, `SourcesPage.tsx:52-59`, `SchedulePage.tsx:32`, `JobDetailSheet.tsx:57-65`, `AppShell.tsx:104`.
- `fetchSources`, `fetchSourceStats` and `fetchJobs` are unused (knip), and `client.ts:102` returns `res.json() as Promise<T>` without validation.
- **Mismatches:**
  1. Source id: the frontend uses `^[a-z0-9_]+$` (`features/sources/sourceSchema.ts:7`), the backend `^[a-z0-9][a-z0-9._-]*$` (`web/routers/sources_router.py:16`). "Add manually" rejects shipped ids such as `design-automation_v3` and `dx-sdk-beta_v7.2.0`.
  2. `JOB_PHASES.sync` includes `parse_render`, which is never emitted. `pipeline/sync_service.py:107-131,184,256,330` emits discover/fetch/sdk/swap/graph (count=5), and the server's labels are ignored.
  3. `JobDetailSheet.tsx:127-131` links `/changes?run_id=…`, but ChangesPage ignores the param and opens the latest run.
  4. Status vocabulary is ad hoc: `OverviewPage.tsx:120` accepts both `success` and `completed`.

**Impact:** The kind of drift that shipped P0–P5 broken (doc 10 §3.3) is still undetectable.

**Root cause:** The backend returns untyped dicts, there's no client codegen, and the drift check compares JSON only and skips feature branches.

**Fix**
- Backend: add Pydantic response models, and export the spec from an app with all plugins loaded.
- Frontend: generate types and per-resource hooks with `openapi-typescript` + `openapi-fetch` (or orval), and delete `models.ts`. Optional: dev-time zod validation.
- CI: run the drift check on every push, and fail on TS drift.
- Fix the four mismatches now: a shared id regex, server-driven phases, a `run_id` param and a status enum.

**Verify:** `tsc` fails when a server field is renamed, the drift job is green, and e2e can add `design-automation_v3` manually.

### FE-8 [High] Keyboard and screen-reader access broken on core flows

Verified ✓ (`ChangesPage.tsx:284-288`, `JobsPage.tsx:114-118`, `GraphExplorerPage.tsx:512`, `FormSection.tsx:22-25`, `Resizable.tsx:338-345`; no axe in `package-lock.json`).

**Evidence**
- Some `TableRow`s respond only to `onClick` (no `tabIndex`, `role` or keyboard handler):
  - `ChangesPage.tsx:284-288`, the only way to open a diff
  - `JobsPage.tsx:114-118`, the only way to open a job
  - `GraphExplorerPage.tsx:512`
- `components/layout/FormSection.tsx:22-25` renders a `<label>` with no `htmlFor`, so every Settings control is unnamed.
- These `Switch`es are unnamed: `SourcesPage.tsx:156`, `SchedulePage.tsx:113`, and `SettingsPage.tsx:190,196,218,224`.
- `Resizable.tsx:342-344`: the separator is focusable but has no arrow keys and no `aria-valuenow/min/max`, which fails the WAI-ARIA window splitter pattern.
- The vault tab strip (`VaultWorkspacePage.tsx:598-631`) puts close buttons inside `role="tablist"`, with no tabpanel and no roving tabindex.
- The lightbox `role="dialog"` (`MarkdownPreview.tsx:182-196`) has no focus trap, and Esc only works when the div has focus.

**Impact:** Keyboard-only users can't open a change or a job. These are WCAG 2.2 AA failures (2.1.1, 1.3.1, 4.1.2), which doc 03 §9 keeps in force. Likely a production blocker for an internal Autodesk tool.

**Root cause:** There's no `jsx-a11y` lint and no axe in CI. Doc 17 P5 claims an axe check, but axe isn't installed.

**Fix**
- Make the first cell a `<button>` or `<Link>`, or use weave `DataGrid` row activation.
- Give `FormSection` `useId()` + `htmlFor`, or use weave `FormControl`.
- Add `aria-label` to switches.
- Use weave `ResizablePanelGroup`, or add Arrow/Home/End handling and value attributes.
- Use weave `Tabs` for vault tabs.
- Run `@axe-core/playwright` on every route, in light and dark.

**Verify:** axe reports 0 serious or critical issues, and a keyboard-only Playwright run opens a diff and a job sheet.

### FE-9 [High] Quality gates can't catch the bugs that exist; e2e targets the live server and mutates the real vault

Verified ✓ (`playwright.config.ts:7`, `vault-crud.spec.ts:10-14`, `graph-explorer.spec.ts:59`, `baseline-screenshots.spec.ts:25`; 15 test files; no `msw`).

**Evidence**
- `web/playwright.config.ts:7` defaults `baseURL` to `http://127.0.0.1:8765`, which is the user's running server. There's no seeded backend.
- `e2e/vault-crud.spec.ts:10-14` creates "E2E Note" in that vault and never deletes it, despite the "create and delete" title. It also relies on `window.prompt`.
- `routes.smoke.spec.ts:30-31` only checks for the dev-only text "185" or "Maximum update depth" (see FE-3).
- `graph-explorer.spec.ts:59` needs an `APS` tree item, so it fails on CI's empty data dir.
- `baseline-screenshots.spec.ts` writes PNGs into the repo but never compares them.
- The 15 Vitest files cover helpers, stores, the sanitizer and one shallow adapter. Nothing tests VaultWorkspacePage tabs/save/conflict, ChangesPage, Settings, JobEventsProvider or invalidation, and there's no MSW.

**Impact:** FE-1, FE-2, FE-3, FE-5 and FE-6 all pass the current gates. `npm run test:e2e` leaves junk notes in the user's real vault.

**Fix**
- Make e2e hermetic. Playwright's `webServer` starts `tas-sync serve --port <random>`, with `TAS_DATA_DIR`, `TAS_VAULT_DIR` and `TAS_CONFIG_DIR` pointing at a temp copy of a seeded fixture (from `tests/golden`). Refuse to run against :8765.
- Fail on any console error, or on any 4xx/5xx outside an allow-list.
- Add axe, `toHaveScreenshot` and a perf budget.
- Add RTL + MSW tests for editor and tab switching, save/409/422, Settings dirty state and Changes pagination.
- Add `eslint-plugin-react-hooks`.

**Verify:** The new tests fail on current code (FE-1/2/3/6) and pass after the fixes. CI e2e is green on a clean clone.

## Medium

### FE-10 Vault tree goes stale after sync/CRUD

- **Evidence:**
  - `vaultTreeMerge.ts:5-14` keeps old children, and `VaultWorkspacePage.tsx:126-140` refetches only the root.
  - `:266-321` uses `loadedFolderPaths` to block re-fetching.
  - `queryInvalidation.ts:23-26,54-56` invalidates only `["vault-tree"]`.
  - Doc 16 V0.7 is ticked but not done. New notes don't appear, and deleted ones linger (clicking gives a 404 and closes the tab).
- **Fix:** Give each folder its own query (`["vault-tree", path]`) and invalidate by prefix on `vault` events. Clear `loadedFolderPaths` and keep expansion state by path.
- **Verify:** Expand a folder and run a scoped sync that adds and removes a note. The tree updates without a reload.

### FE-11 Vault CRUD and editing UX gaps and bugs

- **Evidence:**
  - `moveVaultFile` (`tasSyncApi.ts:119`) is never called, so there's no rename (doc 17 P1).
  - New note/folder only works at the root (`VaultWorkspacePage.tsx:404-433`).
  - It uses native `prompt`/`confirm` (`:355, :405, :421, :437`), and `foo.md` becomes `foo.md.md`.
  - Ctrl+S saves without a dirty check (`:368-369, :393-402`), which touches mtime.
  - `mode` resets on every `fileData` change (`:171-176`).
  - Deleting a dirty note asks "discard?" after it's already deleted (`:435-462`).
  - Missing: V2.2 "Edit notes section", and inspector History/Properties/links (doc 12 §3).
- **Fix:**
  - weave `Dialog`/`AlertDialog` with validation.
  - A tree `ContextMenu` with New here, Rename, Move, Delete, Copy path/wikilink, Reveal, Open on APS and Open in Obsidian.
  - Store the mode per note, guard Ctrl+S on dirty, and add a History tab backed by `/api/changes/versions`.
- **Verify:** Playwright covers create-in-folder, rename (with link rewrite), delete and undo, and the mode survives a save.

### FE-12 Query keys, invalidation, and polling are ad hoc

- **Evidence:**
  - About 30 `useQuery` calls use literal keys.
  - `queryInvalidation.ts:10-67` never invalidates `changes-summary`, `change-runs`, `link-graph`, `meta-graph`, `schedule`, `job` or `job-logs`.
  - Graph fetches with raw `useEffect` (`GraphExplorerPage.tsx:117-159`), so the `["graph"]` invalidation does nothing.
  - `refetchOnWindowFocus` + `staleTime: 15s` (`queryClient.ts:8-9`) plus the Overview banner (`OverviewPage.tsx:224-229`) cause layout shift.
  - Jobs polls every 3 s (`JobsPage.tsx:47`). Logs re-fetch 500 lines every 2 s even for finished jobs (`JobDetailSheet.tsx:54-68`), although the backend supports `after=`.
  - `byApi.sort` mutates cached data during render (`OverviewPage.tsx:405`).
- **Fix:**
  - Add a `queryKeys` factory and a map from `data_changed.resources` to keys (doc 16 §7.1).
  - Set `staleTime` per resource and move Graph to `useQuery`.
  - Use a log cursor and stop polling finished jobs.
  - Replace the banner with a header progress bar, and copy arrays before sorting.
- **Verify:** After a sync, every view updates without a focus change, and the network is idle when nothing runs.

### FE-13 Session/SSE robustness: token in URL, no 401 recovery, per-tab streams, blank screen on slow start

- **Evidence:**
  - `JobEventsProvider.tsx:66-70` sends `?token=`, which ends up in uvicorn logs.
  - The token is fetched once (`client.ts:31-44`). `security.py:14-38` makes a new token on each restart (non-loopback, no `TAS_API_TOKEN`), so every call returns 401 afterwards. EventSource doesn't retry on 401, and there's no 401 handler.
  - Each tab opens its own `EventSource`, so six tabs hit the 6-connection cap.
  - `main.tsx` awaits `initApiSession()` with no timeout, so the page stays blank.
- **Fix:**
  - Use an HttpOnly SameSite=Strict cookie, or SSE over fetch with headers.
  - On a 401, re-init once and reconnect.
  - Elect a BroadcastChannel or SharedWorker leader for SSE.
  - Render the shell right away, with a 5 s session timeout.
- **Verify:** After a server restart with an auto token, the UI recovers without a reload, and 8 tabs stay responsive.

### FE-14 Diff viewer is not a diff viewer

- **Evidence:**
  - `DiffView.tsx:53-59`: unified is a plain `<pre>` with no colours or line numbers.
  - `:30-51`: side-by-side shows the before/after JSON of semantic items.
  - Severity badges all look the same (`:72-74`).
  - There are no pickers, swap, hunk nav, copy patch or virtualization, and doc 12 §4 / R7 stretch weren't built.
- **Fix:** Use `@codemirror/merge` (`MergeView` + `unifiedMergeView`) with the editor theme. Add from/to pickers, severity tokens with icon and text, and a `/changes/compare?page=&from=&to=` route.
- **Verify:** RTL tests cover both modes, and a 2k-line diff renders in < 500 ms (doc 12 §9).

### FE-15 Dead or misleading settings and forms

- **Evidence:**
  - Editor prefs are saved (`SettingsPage.tsx:76-87, 205-239`) but never read. `CmMarkdownEditor` hard-codes `lineWrapping`, and there's no autosave (doc 17 P4 claims both are done).
  - "Test connection" (`:101-110`) tests the saved config, not the form.
  - `/api/config/schema` is unused, so there are no restart-required flags.
  - There's no validation (no zod), and `Number("")` becomes 0.
  - The nav is `hidden md:flex` (`:117`), so nothing shows below 768 px.
  - Schedule: "Every N hours" vs "Interval (minutes)" (`SchedulePage.tsx:126,130`), raw ISO (`:151,157`), errors only in toasts, and `watch` duplicates `isDirty`.
- **Fix:**
  - Apply prefs through `Compartment`s, and add debounced autosave with `If-Match`.
  - Test the connection with the form's values.
  - Build a schema-driven zod form with inline errors, restart badges and a responsive section `Select`.
  - Fix the Schedule label and show times with a timezone.
- **Verify:** Font size and wrap visibly change the editor, and a Playwright test checks inline errors.

### FE-16 Feature-flag leaks and fragmented IA/search

- **Evidence:**
  - Feature-flag leaks:
    - The palette uses `ALL_NAV_ITEMS` (`AppShell.tsx:328`) and always offers graph/Neo4j actions (`:341-345`).
    - "Neo4j not connected" shows even when Neo4j is disabled (`OverviewPage.tsx:162-176`).
    - "Publish to Neo4j" shows unconditionally (`GraphExplorerPage.tsx:427-432`).
    - The checklist always links to `/graph`.
  - Naming is inconsistent: "Activity" vs "Jobs" (`JobsPage.tsx:32,76`).
  - Search is fragmented:
    - Ctrl+K always goes to `/graph?focus=` (`AppShell.tsx:352`).
    - Ctrl+P returns titles only.
    - `/search` never opens vault notes and isn't debounced (`SearchPage.tsx:89,116-121`).
  - There's no vault FTS (doc 12 §3), and Links is a raw 500-row table (`LinksPage.tsx:24,41-64`).
- **Fix:**
  - One feature-aware command/shortcut registry.
  - A unified `/search` (Notes FTS | Pages | Entities) whose results open vault tabs, plus palette modes.
  - Call it "Activity" everywhere.
  - Replace Links with backlinks or a local graph.
- **Verify:** With `feature_graph=false` nothing graph-related appears, and "assets batch create" opens the vault note.

### FE-17 God components and render hot paths

- **Evidence:**
  - VaultWorkspacePage: 851 LOC, 12 `useState`, 6 effects, 3 queries. GraphExplorerPage: 683 LOC, 13 `useState`. AppShell: 366 LOC.
  - Whole-store subscriptions (`VaultWorkspacePage.tsx:113`, `GraphExplorerPage.tsx:94`).
  - Each Split-mode keystroke parses twice (`:154` plus the preview) and builds a new `MarkdownIt` (`MarkdownPreview.tsx:97`).
  - The key listener is re-subscribed every render (`:393-402`).
- **Fix:**
  - Split VaultWorkspacePage into `useVaultTree`, `useVaultDocument`, `useSaveNote`, `VaultTabs`, `EditorPane` and `VaultInspector`.
  - Split GraphExplorerPage into `GraphToolbar`, `GraphInspector` and `useGraphData`.
  - Use `shallow` selectors, `useDeferredValue` and a memoized MarkdownIt.
- **Verify:** Profiler commits stay under 16 ms while typing in Split, with no tree re-render.

### FE-18 Global keyboard shortcuts swallow input; help documents shortcuts that don't exist

- **Evidence:**
  - `AppShell.tsx:190-195` only exempts `INPUT`/`TEXTAREA`. A scratch probe on `.cm-content` got `defaultPrevented=true` and Help toggled, so `?` can't be typed in the editor.
  - `e.key === "k"` fails with CapsLock or Shift.
  - Graph's `f`/`0`/`+`/`-` keys (`GraphExplorerPage.tsx:266-288`) fire inside the filters TreeView.
  - `HelpDrawer.tsx:18-24` lists `g then o/c/j`, which doesn't exist, and omits Ctrl+P, Ctrl+S, `?` and the graph keys. The doc 12 §2 keys are missing.
- **Fix:** One shortcut registry, scoped per route, with an `isEditableTarget()` guard (INPUT, TEXTAREA, SELECT, `isContentEditable`, `.cm-editor`, `[role=tree]`). Generate the help sheet and palette `CommandShortcut`s from it.
- **Verify:** The probe inserts `?`, and a unit test checks that help matches the registry.

### FE-19 Missing fonts cause failed requests and console errors on every load

- **Evidence:**
  - Weave CSS loads `/fonts/ArtifaktElement-*.woff2`, but `web/public/fonts/` only has a README, and the server returns 404 (`system_router.py:206-218`).
  - The fallback in `web/src/index.css:24-28` uses the family name "Artifakt Element" (with a space), so it never overrides weave's.
  - Result: up to 6 failed requests per load, and a "no console errors" gate can't pass. Doc 14 D3 is still open.
- **Fix:** Ship the licensed woff2 files, or override using the exact family name (`src: local("Segoe UI")…`), or set `--font-family-main` to a system stack.
- **Verify:** The smoke test shows zero `/fonts` requests or 404s.

### FE-20 Digest export link bypasses auth and exports only one run

- **Evidence:** `ChangesPage.tsx:166-170` is a bare `<a href="/api/changes/digest/{to}" download>`. It returns 401 in token mode (Docker/LAN) and exports only one run.
- **Fix:** Fetch with headers into a Blob and use `URL.createObjectURL`, or use a short-lived signed URL. Call `/api/changes/digest?from_run=&to_run=&format=md|json` (doc 11 §8).
- **Verify:** Export works with `TAS_API_TOKEN` set and matches the selected interval.

### FE-21 Graph explorer loses the user's mental map; dead ends

- **Evidence:**
  - `GraphCanvas.tsx:263-272` re-adds every element and re-runs the full layout on each change, Expand included. Layouts are never stopped (`:130-133`).
  - Expand has no error handling (`GraphExplorerPage.tsx:233-251`).
  - The inspector has no "Open note" (`:569-624`, doc 17 P3).
  - The canvas is `role="img"` with no keyboard access, and colours are hard-coded hex (`#8b949e`).
- **Fix:** Add elements incrementally with `cy.add` and lay out only the new nodes (fcose `fixedNodeConstraint`, `randomize:false`). Stop the running layout before starting another. Add "Open in vault", a try/catch with a toast, and a token-based fallback colour.
- **Verify:** Expand keeps node positions, and Playwright can click "Open in vault".

### FE-22 Overview and onboarding don't guide a new user

- **Evidence:**
  - `SetupChecklist.tsx:56-130` has no state, and "Add an API from a URL" doesn't open the dialog.
  - The "10–20 minutes" estimate doesn't fit 26 sources and about 6.3k pages.
  - Up to 4 banners stack (`OverviewPage.tsx:145-205`), and the recent rows aren't clickable.
  - The doc 12 §6 tiles are missing.
- **Fix:**
  - Derive checklist state from `/api/dashboard` and sources.
  - Add `/sources?add=url`.
  - Merge the banners into one "Needs attention" list.
  - Make rows interactive and add the §6 tiles.
- **Verify:** The doc 14 R7 usability script passes: add an API from a URL, sync, then open the note and diff, all within 5 minutes.

## Low

| ID | Title | Evidence | Fix | Effort |
|---|---|---|---|---|
| FE-23 | No lint/format; dead code and deps | No ESLint or Prettier. Stray `eslint-disable` at `GraphCanvas.tsx:252`. 43 `as T` casts on API data. `tsconfig.app.json` unused; e2e and config files not type-checked. Persisted stores have no `version`/`migrate`. knip reports unused `mermaid`, `@codemirror/autocomplete`, `@lezer/markdown`, `@types/dompurify` and `vaultTreeUtils.ts`, plus 34 unused exports (e.g. `moveVaultFile`, `fetchSources`/`fetchSourceStats`/`fetchJobs`, `deleteJson`, `PageInsetSection`, `AppToolbar`/`InlineMeta`/`PanelFooter`/`PanelHeader`) | ESLint flat config (typescript-eslint, react-hooks, jsx-a11y, import), Prettier and knip in CI. Remove dead code, add store versions, type-check e2e and configs | S |
| FE-24 | weave-shadcn under-used | 367-LOC `Resizable.tsx` duplicates weave 1.1.0 `ResizablePanelGroup`/`ResizablePanel`/`ResizableHandle`. `AlertDialog`, `Pagination`, `DataGrid`, `ContextMenu`, `Kbd`, `TreeTable`, `Combobox`, `ScrollArea` and `CommandShortcut` are never used. Custom tab strip and ad hoc bordered panels (doc 16 §7.6) | Use weave primitives. Upstream a virtual TreeView, Prose, diff tokens and closable Tabs (doc 13). Verify: `Resizable.tsx` removed, baselines unchanged | M |
| FE-25 | i18n and time formatting | Hard-coded English. Raw ISO at `SchedulePage.tsx:151,157`, `AppShell.tsx:278` and `JobDetailSheet.tsx:135`. `toLocaleString` at `JobTray.tsx:71`. "Local timezone" for cron is ambiguous | `Intl` helpers that show the timezone; weave `Timestamp`; show the server timezone on Schedule. Add i18n only if needed. Verify: snapshots with a fixed TZ and locale | S–M |
| FE-26 | Preview fidelity vs Obsidian | `wikilinkPlugin.ts:94-101` treats the whole `[[…]]` as the label, so alias and heading links don't resolve. No embeds or callouts. External links open in the same tab. Frontmatter objects render as `[object Object]` (`MarkdownPreview.tsx:42`). The outline is capped at 48 entries (`VaultWorkspacePage.tsx:794`) | Parse alias/heading/block refs, add a callout plugin, `target=_blank rel=noopener`, a structured value renderer and "show all" in the outline. Verify: unit tests per syntax | S–M |
| FE-27 | Misc polish | `appNotify` records every toast (`notifyApp.ts:70`). The tray shows a long absolute time (`JobTray.tsx:70-73`). The tree filter only searches loaded nodes (`FileTree.tsx:59-76`, doc 16 V3.4). The first-paint script is injected with ~130 leading spaces. No favicon `<link>` or `<noscript>` | Record only actionable notifications, use relative time, add a server-side filter, tidy `index.html` | S |

## Planned vs implemented (docs 03, 12, 16, 17)

Every item below is not implemented, except where the Status column says otherwise.

| Area | Planned | Doc ref | Status |
|---|---|---|---|
| Search | Vault FTS with snippets; palette sources for notes, pages and actions | 12 §2–3, §7; 16 §7.4 | `/search` covers entities and pages only and never opens notes |
| Changes | `/changes/compare`, pickers, swap, origin chip; 7d/30d intervals; Added/Removed/Modified/Moved tiles | 12 §2, §4, §6 | Last/All/Custom run only |
| Changes | Source, event and origin filters; pagination | 12 §4; P4 | Only category, severity and text filters. Pagination regressed (FE-6) |
| Diff | `@codemirror/merge`, hunk nav, copy patch, virtualization | 12 §4; R7 stretch | Plain `<pre>`/JSON (FE-14) |
| Vault doc | Header actions (Open on APS, `obsidian://`, Copy wikilink, Resync); History and editable Properties; conflict actions and panel | 12 §3; 16 V2.5 | Read-only owner/path/page_id; generic conflict alert |
| Editor | Lock gutter, toolbar, `[[` autocomplete, autosave; scroll-sync; persisted split mode | 12 §3; 16 V2, V2.4 | Shaded region only, and buggy (FE-2). Mode resets |
| Preview | Callouts; external links in a new tab | 12 §3 | Missing (FE-26) |
| Tree / CRUD | Virtualized, badges, context menu, DnD, reveal, server filter; rename/move; refresh expanded folders; V0 exit test | 12 §3; 16 V0, V0.7, V2.6, V3.3–3.7; 17 P1 | Icons only. Rename helper unused. Only the root refreshes (FE-10). Exit test never run |
| Tabs / keys | weave Tabs, middle-click, Ctrl+W, overflow; Ctrl+Shift+F, Ctrl+E, Ctrl+\, `]c`/`[c`, `g o/c/j`, `/` | 12 §2–3; 16 V3.6; 03 §9 | g-sequences documented but don't exist (FE-18) |
| Sources / Schedule | DataGrid, optimistic toggles, last-run columns; debounced URL resolve; TOC scope tree; per-scope schedule; plan preview | 12 §5; 11 §5 | Plain table, textarea of prefixes. Plan preview is CLI-only |
| Overview | Top breaking changes, counts by owner, Open in Obsidian, Neo4j alert only when enabled | 12 §6 | Missing (FE-16, FE-22) |
| API / architecture | Generated client with CI drift failure; lint ban on raw hex; zustand job store; `createBrowserRouter` | 12 §8; 11 §1.6; 14 R6 | Hand-maintained (FE-7). No ESLint. Job store hand-rolled (works). BrowserRouter (acceptable) |
| Quality gates | Seeded smoke with no console errors, MSW, visual and axe, perf budgets, responsive matrix (375–1440) | 12 §9; 16 V4, §7.9; 17 P5; 03 §10 | axe not installed. Budgets exceeded (FE-4, FE-9) |
| Settings | zod validation, prefs applied, restart flags | 17 P4; 11 §14 | Prefs never read (FE-15) |
| Cross-cutting | Data-freshness policy; shared dirty guard; self-hosted Artifakt font | 16 §7.1–7.2, §7.11; 14 D3 | Partial: dirty guard buggy (FE-3), no freshness policy (FE-12), fonts 404 (FE-19) |

## Strengths to keep

- **TypeScript:** `strict`, zero `any`, and real weave types (the `declare module` shim is gone).
- **Lazy loading:** route-level `React.lazy` + `Suspense`, and CodeMirror correctly lazy with a Textarea fallback.
- **Error handling:** `ApiError` carries `code`/`hint`/`detail`. 4xx responses aren't retried. A 409 `job_active` shows a clear toast.
- **SSE:** typed events, snapshot handling, the #185 empty-array fix (`useActiveJob.ts:16-23`), and a connection toast with a 5 s grace period.
- **Preview safety:** `html:false` + DOMPurify, with a sanitizer test. Images load lazily, code blocks have copy buttons, and the outline has scroll-spy.
- **Drafts:** dirty = draft ≠ base, and a refresh never overwrites a dirty draft. Also a `beforeunload` guard, If-Match saves, a 409 ConflictDialog, and 413/415 handling.
- **Tree:** paging, in-flight dedupe, `useTransition` merges and URL-driven tabs.
- **GraphCanvas:** clean lifecycle, cursor-anchored zoom, persisted view settings and focus mode.
- **Shell:** first-paint theme script, density tokens, `PageFrame`/`PageBlock`, one `h1` per page, skip link, per-route titles.
- **Navigation:** feature-gated sidebar, URL-synced Changes filters, and "Open in vault" links from Changes.

## Enhancement opportunities (ranked)

Ranked by value ÷ effort.

1. **Contract-first frontend (L):** Pydantic response models → generated client and hooks → `queryKeys` → invalidation driven by `data_changed.resources`. Removes the FE-7/FE-12 class of bugs.
2. **Hermetic quality gate (M–L):** seeded backend; fail on console errors or 4xx/5xx; axe in light and dark; `toHaveScreenshot` at 768/1024/1440; bundle and "largest note" budgets; RTL + MSW; `react-hooks` and `jsx-a11y` lint.
3. **Editor engine (M):** marker-derived regions, lock gutter, pref `Compartment`s, autosave with If-Match, `[[` autocomplete from `/api/pages`, Obsidian-style preview, and an outline built from the CodeMirror syntax tree.
4. **Diff and history (M):** MergeView, word highlights, hunk navigation, History tab, compare route, copy patch, chips. "Explain this change" only if an LLM provider is approved.
5. **Unified command and search (M):** one registry, palette modes, vault FTS with snippets, recent and pinned notes.
6. **Scalable tree (M–L):** `@tanstack/react-virtual` or react-arborist, roving focus, reveal, context menu, drag and drop, server-side filter, per-folder queries.
7. **Bundle diet (S–M):** vendor-only chunks, hljs core, weave tree-shaking, prefetch on hover, immutable cache headers (backend), skeleton-first shell.
8. **Multi-tab coordination (M):** an SSE leader tab, cross-tab draft conflict detection, shared notifications.
9. **Watchlists and personal views (M):** pinned items, breaking-change alerts, saved filters.
10. **PWA and Obsidian integration (S):** a manifest and offline shell, plus "Open in Obsidian" everywhere.
11. **Storybook/Ladle for adapters (M):** doubles as a test bed for weave upstreaming.
12. **Client observability (S–M):** web-vitals and errors sent to `/api/client-logs`, plus Profiler budgets.
13. **Timezone and i18n (S):** central `Intl` formatting; i18n only if needed.

## Backend dependencies (fixes the frontend needs from the API)

- **FE-5:** the renderer emits `json`/`http`/`bash` fence languages (doc 11 §3).
- **FE-6:** `ChangeRecord` returns `from_version_id` and `to_version_id`; the endpoint groups and paginates server-side.
- **FE-7, typed API:**
  - Pydantic response models on every route.
  - Spec exported with all plugins loaded, so graph, ontology and cypher are included.
  - Drift check on every branch.
- **FE-7, contract fixes:**
  - A shared source-id regex.
  - Phase keys and labels as the single source of truth.
  - A `run_id` filter on changes.
  - A run/job status enum.
- **FE-20:** `/api/changes/digest?from_run=&to_run=&format=` works with header auth or a short-lived signed URL (doc 11 §8).
- **FE-13:** stop accepting `?token=` (uvicorn logs it). Use a cookie, or SSE that can send headers. Keep the token stable across restarts, or provide a way to re-authenticate.
- **Sources page:** `/api/sources/stats` adds last synced, last changed and failures (doc 11 §8).
- **FE-19 and caching:** `/fonts/*` currently returns 404, and hashed assets need immutable cache headers.
- **FE-10, FE-27:** a server-side vault tree filter (doc 16 V3.4), and per-folder listings that can be invalidated on their own.
- **FE-9:** `tas-sync serve` must run on a random port against temp `TAS_DATA_DIR`, `TAS_VAULT_DIR` and `TAS_CONFIG_DIR` for hermetic e2e.
