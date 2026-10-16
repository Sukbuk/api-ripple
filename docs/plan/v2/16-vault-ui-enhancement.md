# 16 — Vault UI Enhancement Plan

Date: 2026-10-16 · Status: **decisions confirmed 2026-10-16 (see §6) — ready for V0; no code changed yet**
Scope: `web/src/features/vault/*`, `web/src/ui/adapters/*`, `web/src/components/QuickOpenDialog.tsx`, `source/tas_sync/web/routers/vault_router.py`, plus cross-app UI recommendations (§7).
Builds on: [12-ui-ux-spec.md](12-ui-ux-spec.md) (Vault workspace spec), [15-vault-contract-v2.md](15-vault-contract-v2.md), lessons in `docs/tasks/lessons.md`.

## 1. Why the Vault feels clunky and unresponsive

Root causes, in order of user impact. Each was confirmed by reading the code (file refs are current as of `ba56669`).

| # | Symptom | Root cause | Where |
|---|---------|-----------|-------|
| A | "Slow tree / lag when opening folders" | `GET /api/vault/tree` calls `store.get_vault_manifest()` **once per entry**; each call opens a new SQLite connection and runs `PRAGMA journal_mode=WAL`. A 200-entry folder = 200 connections + 200 queries. | `vault_router.py:26-40`, `store/db.py:190-197,1473` |
| B | Notes beyond the first 120/200 in a folder are unreachable from the tree | Server truncates alphabetically at 200 (before the dot-file filter); client truncates again at 120 with a disabled placeholder row. No paging. Only Quick Open can reach the rest. | `vault_router.py:19,61-63`, `vaultTreeCap.ts:4` |
| C | Expanded folders go empty / "tree resets itself" | `useEffect([treeData])` replaces `treeNodes` with the root listing and clears `loadedFolderPaths` on **every** refetch. `refetchOnWindowFocus: true` + `staleTime: 15s` means alt-tabbing wipes all lazily loaded children while `expanded` still lists them. | `VaultWorkspacePage.tsx:88-93`, `queryClient.ts` |
| D | Notes look like raw text | `MarkdownPreview` renders markdown inside a `<pre>`. No headings, tables, code highlighting, frontmatter handling, images, or links. | `ui/adapters/MarkdownPreview.tsx` |
| E | MOC notes (`_aec.md`, etc.) are dead ends | Notes are full of `[[APS/…/Page.md]]` wikilinks; nothing parses or navigates them. | vault notes; no resolver in UI |
| F | Unsaved edits silently lost | One shared `draft` state. Switching tabs reloads from the query cache. A background refetch (sync finished, window focus) resets `draft` via `useEffect([fileData])`, overwriting typing. Closing a dirty tab, reload, or navigating away has no guard. | `VaultWorkspacePage.tsx:115-121,274-298` |
| G | Closed tab comes back | `closeTab` removes the tab but the URL still points at it; the `routePath` effect re-runs whenever `treeNodes` changes (every lazy load) and reopens it. | `VaultWorkspacePage.tsx:123-128` |
| H | Edit button on tool-owned notes leads to a failed save | The editor is a plain `<Textarea>`; `readOnlyRanges` is a stub. User can edit the generated region and only learns on save (`422`). | `MarkdownEditor.tsx`, `vault_router.py:157-165` |
| I | Save conflicts are a dead end | `409` shows generic "Could not save". `DiffView` exists but is unused here. No reload / overwrite / merge. The conflict banner has no link to the files. | `VaultWorkspacePage.tsx:201-213,223-231` |
| J | Vault is stale after a sync finishes | `invalidateForJobEvent` has no `vault-tree` / `vault-file` / `vault-conflicts` invalidation. | `jobs/queryInvalidation.ts` |
| K | Layout breaks on narrow viewports | Fixed 3-col grid `minmax(12rem,18rem) / 1fr / minmax(14rem,20rem)`, no resize, no collapse, no responsive fallback. Split mode uses `md:` (viewport) not container width. | `vaultWorkspace.css` |
| L | Filter is misleading | Filters only nodes already loaded; typing "Pagination" finds nothing until every parent folder has been expanded. | `FileTree.tsx:22-38` |
| M | Errors are silent | `loadFolderChildren` has `try/finally` with no `catch` (unhandled rejection, no UI). `treeHint` is global and never cleared. No per-folder loading state. | `VaultWorkspacePage.tsx:141-167` |
| N | Non-markdown files crash the viewer | Tree marks any non-folder as openable; `GET /file` does `raw.decode("utf-8")` → 500 on images/binaries. No size cap. | `vault_router.py:101-112` |
| O | Impure state updater | `handleExpandedChange` triggers fetches inside a `setState` updater (double-invoked in StrictMode; only the in-flight guard hides it). | `VaultWorkspacePage.tsx:187-199` |
| P | Quick Open returns wrong/missing hits | cmdk applies its own client-side fuzzy filter on top of server results (hides valid hits); no debounce; empty state always says "Type to search"; no recents. | `QuickOpenDialog.tsx` |

Smaller issues: raw `<input>` filter has no `bg`/focus ring (likely wrong in dark mode); tab bar uses `role="tablist"` on plain buttons (no `role="tab"`, no arrow-key nav); status conveyed with `•`/`⚠` text glyphs; Outline items are not clickable and use `key={line}` (duplicate keys); `owner` is mapped into tree nodes but never rendered; tree has no icons, no "reveal active file", no context menu.

## 2. Target experience

A calm, IDE-style knowledge-base workspace (Obsidian/VS Code feel) using the existing weave-shadcn tokens — **no new visual language**, just correct use of it.

- **Explorer (left):** virtualized tree, folders first, kind icons, owner/conflict badges, inline loading + error rows, "Load more" paging, filter that searches the whole vault, auto-reveal of the active note.
- **Editor (center):** rendered Markdown by default; CodeMirror 6 editor with the generated region locked (visibly shaded, not editable) for tool-owned notes; per-tab drafts; Ctrl+S; dirty indicator; sticky toolbar.
- **Inspector (right, collapsible):** Properties (frontmatter table, owner, page id, source URL, last synced), Outline (click to scroll), Backlinks, Conflicts (with diff + resolve).
- **Panes:** resizable + collapsible, widths remembered; below 1024px the explorer and inspector become drawers (phone widths not targeted).
- **Everything keyboard reachable:** Ctrl+P quick open, Ctrl+S save, Ctrl+W close tab, Ctrl+Tab cycle, Ctrl+B toggle explorer, arrow-key tree/tab navigation.

## 3. Work plan (phased; each phase independently shippable)

Phase gate (per `lessons.md`): a phase is done only when unit tests pass **and** a Playwright run against a real ~6k-note vault loads `/vault`, expands a 300-item folder, opens/edits/saves a note with zero console errors.

### V0 — Stop the bleeding (bugs; ~1–2 days)
Highest value, lowest risk. No new dependencies.

- [ ] **V0.1 Backend N+1 (A):** add `Store.get_vault_manifest_many(paths) -> dict` (single connection, `WHERE note_path IN (…)`); use it in `/tree`; build one `Store` per request. Move `PRAGMA journal_mode=WAL` out of per-call `connect()` into DB init (verify WAL persists; keep `busy_timeout`).
- [ ] **V0.2 Tree paging (B):** `/tree?path=&offset=&limit=` → `{nodes, total, next_offset}`; sort **folders first**, then name (case-insensitive); filter dot-files *before* slicing; drop client-side 120 cap in favour of "Load more (N remaining)" row.
- [ ] **V0.3 Tree state (C, M, O):** stop resetting `treeNodes` on refetch — set `refetchOnWindowFocus:false` and `staleTime: Infinity` for `vault-tree`; seed state once, merge on explicit refresh. Move fetch side-effects out of the state updater. Add `catch` → per-folder error row with Retry, and per-folder loading row; scope truncation hints per folder.
- [ ] **V0.4 Drafts & dirty guard (F):** `vaultDraftsStore` keyed by path `{draft, baseEtag}`; dirty = `draft !== base`. Reload server content into draft **only if not dirty**; if dirty and server etag changed, show a "Changed on disk" banner (Reload / Keep mine / Compare). Confirm on closing a dirty tab; `beforeunload` guard.
- [ ] **V0.5 Tab/route sync (G):** make the URL the single source of truth for the active tab; `closeTab` navigates to the next tab (or `/vault`); remove the effect that re-opens from `treeNodes`. Drop tabs whose file 404s (with a toast) and prune persisted tabs on load.
- [ ] **V0.6 Non-markdown & big files (N):** `/tree` returns `openable` (markdown only) and `size`; `/file` returns `415` for non-text and `413` above a cap (e.g. 2 MB) with a friendly UI state ("Binary file — open externally").
- [ ] **V0.7 Invalidate after sync (J):** in `queryInvalidation.ts`, invalidate `vault-tree`, `vault-file`, `vault-conflicts` on `job_completed|partial` (and on a new `vault` resource in `data_changed`). Refresh only expanded folders (re-fetch each loaded folder, merge by path) so state is preserved.
- [ ] **V0.8 Quick Open (P):** `shouldFilter={false}`; 150 ms debounce; loading and "No matches" states; recent notes (from tabs store); `limit` capped server-side.
- [ ] **V0.9 Quick wins:** replace raw filter `<input>` with weave `Input`; real `role="tab"`/`aria-selected` tabs with arrow-key nav; Outline `key` fix; `aria-live` for save status.
- Tests: Vitest for merge/paging/draft store/tab-route logic; pytest for manifest batching, paging order, 413/415; extend `routes.smoke.spec.ts` with expand-300-folder + edit/save + window-refocus-preserves-state.

**Exit:** expanding the largest vault folder responds in < 300 ms (server) / no dropped frames; alt-tab never collapses the tree; no edit is ever lost in the dirty-tab scenarios above; every note in a 1,000-item folder is reachable.

### V1 — Rendering that makes notes readable (~2–3 days)
- [ ] **V1.1 Real Markdown preview (D):** `markdown-it` is already in the lockfile transitively — add it directly (+ `markdown-it-anchor`, task-lists, footnotes) with a **sanitizer (DOMPurify)**; render frontmatter as a collapsed properties card, not body text. Styles from weave `weave-prose` + tokens.
- [ ] **V1.2 Code blocks:** highlight with Shiki or highlight.js, lazy-loaded; copy button; language label.
- [ ] **V1.3 Wikilinks & backlinks (E):** `GET /api/vault/resolve?link=` (and a `links` list on `/file`) → resolve `[[path]]`/`[[Title]]` against `note_index`; render as in-app links (open in tab, Ctrl/middle-click → new tab); broken links styled distinctly. Backlinks via a `note_links` query (or computed from the existing graph links if available — confirm in V1 spike).
- [ ] **V1.4 Images:** CDN images render with `loading="lazy"`, fixed aspect-ratio placeholders (no layout shift), alt text, click-to-zoom.
- [ ] **V1.5 Outline:** parse headings from the rendered AST (ignores code fences); click scrolls the preview; scroll-spy highlight.
- Exit: MOC and API-reference notes render as formatted docs; every `[[link]]` in `_aec.md` navigates; XSS test (`<script>`, `javascript:` links) passes.

### V2 — Real editor with protected regions (~3 days)
- [ ] **V2.1 CodeMirror 6 adapter** behind the existing `MarkdownEditor` interface (lazy-loaded chunk; Markdown language, line wrap, search, undo history, theme from weave tokens, dark-mode aware).
- [ ] **V2.2 Protected regions (H):** implement `readOnlyRanges` using a CM transaction filter + shaded decoration; ranges come from `parse_note().generated` offsets (return `generated_range` from `/file`). Tool-owned notes open in Preview with an "Edit notes section" affordance; generated section can never be modified, so `422` becomes unreachable in normal use (kept as server defence).
- [ ] **V2.3 Save UX (I):** Ctrl+S; Save enabled only when dirty; optimistic "Saved ✓ 12:04"; `409` → conflict dialog (DiffView side-by-side: *Yours* vs *On disk*; actions Reload / Overwrite / Copy mine). Surface `422` as inline message pointing at the protected range.
- [ ] **V2.4 Split mode:** container-query based (`@container`), synchronized scrolling, persisted per user.
- [ ] **V2.5 Conflicts panel:** the top banner links to a Conflicts list in the Inspector (jump to note, compare generated-vs-disk using `DiffView` unified mode).
- [ ] **V2.6 CRUD (decision 1):** full create / rename / delete from the UI.
  - **API:** `POST /api/vault/file` (create, fails if exists), `PATCH /api/vault/file` (rename/move, `{from, to}`), `DELETE /api/vault/file?path=` (`If-Match` required), `POST /api/vault/folder` (new folder), `DELETE /api/vault/folder` (empty only unless `recursive=true` + typed confirmation). All paths go through `safe_vault_relative`/`resolve_vault_path`; writes are atomic (temp file + replace) and update `vault_manifest` and `note_index`.
  - **Ownership rules:** user-owned notes/folders: full CRUD. Tool-owned notes: edit the user region only; **rename/move/delete are allowed but flagged** — the next sync would recreate them, so the UI warns ("will be regenerated on next sync"). Permanently excluding a page from sync is out of scope. Folders containing tool-owned notes get the same warning.
  - **Rename safety:** rewrite inbound `[[wikilinks]]` in other notes (preview list + confirm), update open tabs/drafts, and redirect the URL.
  - **Delete safety:** confirm dialog naming the file and its backlink count; move to `vault/.trash/<timestamp>/` (dot-folders are already hidden from the tree) instead of hard delete; toast with **Undo** that restores it. Trash is pruned by retention.
  - **UI:** "New note" / "New folder" buttons in the Explorer header and context menu, inline rename (F2), Delete key, template picker for new notes (reuse `vault-templates/`), name validation (illegal chars, `.md` suffix, collisions) shown inline.
  - **Tests:** pytest for path traversal, collision, atomicity, trash/restore, link rewrite; Playwright for create → edit → rename → delete → undo.
- Exit: user cannot type in generated text; save conflict path and CRUD flows covered by Playwright; editor chunk lazy so `/overview` bundle does not grow.

### V3 — Layout, navigation, polish (~2–3 days)
- [ ] **V3.1 Resizable/collapsible panes (K):** `react-resizable-panels` (or weave primitive if one ships); persist sizes; double-click divider resets; Ctrl+B / Ctrl+Alt+B toggles.
- [ ] **V3.2 Responsive:** ≥1280 three panes; 1024–1279 inspector collapsed to icon rail; <1024 explorer + inspector as weave `Sheet` drawers with a top toolbar; test at 375/768/1024/1440.
- [ ] **V3.3 Virtualized tree (B, L):** replace weave `TreeView` render for large lists with `@tanstack/react-virtual` (flattened visible rows, ARIA `tree`/`treeitem`, roving tabindex, ←/→ expand/collapse, Home/End, type-ahead). Keep `FileTree` adapter signature so pages don't change.
- [ ] **V3.4 Server-side filter (L):** filter box queries `/api/vault/search` (debounced) and shows a flat results list with path breadcrumbs; clearing returns to the tree. Match highlighting.
- [ ] **V3.5 Reveal & breadcrumbs:** opening a note via URL/Quick Open/wikilink expands and scrolls the tree to it; breadcrumb bar above the editor (click segment → folder listing).
- [ ] **V3.6 Visual polish:** kind icons (lucide `Folder`, `FileText`, `FileLock` for tool-owned, `Pencil` for user-owned), owner/conflict badges (shape + text, not colour alone), tab overflow menu, middle-click/`Ctrl+W` close, empty states with an action ("Run a sync"), skeleton rows instead of generic skeleton, `prefers-reduced-motion` respected, 150–200 ms transitions, visible focus rings, hit targets ≥ 32 px (44 px on touch).
- [ ] **V3.7 Context menu:** copy path, copy `[[wikilink]]`, open in new tab, reveal, plus the CRUD actions from V2.6.
- Exit: Lighthouse a11y ≥ 95 on `/vault`; axe clean; keyboard-only walkthrough (open, edit, save, close) passes; works at 768px.

### V4 — Performance budget & telemetry (~1 day, parallel)
- [ ] Bundle: CodeMirror, Shiki/hljs, markdown-it split into lazy chunks; `/vault` route chunk budget ≤ 250 KB gz initial.
- [ ] Add `Server-Timing` header on `/tree` and `/file`; log slow (>250 ms) requests.
- [ ] Vitest perf test: render 5,000-row virtualized tree < 100 ms; filter keystroke < 16 ms.
- [ ] React Profiler pass on editor typing (no tree re-render: memoize FileTree props, split Zustand selectors — `useVaultTabsStore()` currently subscribes to the whole store).

## 4. Proposed component structure

```
features/vault/
  VaultWorkspacePage.tsx        # thin: layout + providers only (433 lines → ~80)
  state/ vaultDraftsStore.ts, vaultTabsStore.ts (selectors), vaultTreeStore.ts
  explorer/ VaultExplorer.tsx, VirtualTree.tsx, TreeRow.tsx, ExplorerSearch.tsx
  editor/  VaultTabs.tsx, NoteToolbar.tsx, NoteEditor.tsx, NotePreview.tsx, ConflictDialog.tsx
  inspector/ Inspector.tsx, Properties.tsx, Outline.tsx, Backlinks.tsx, Conflicts.tsx
  hooks/ useVaultTree.ts, useNote.ts, useVaultShortcuts.ts
ui/adapters/  MarkdownEditor (CM6), MarkdownPreview (markdown-it), FileTree (virtual), DiffView (reuse)
```
Splitting the 433-line page is what makes V0.4/V0.5 testable; do it incrementally inside V0, not as a big-bang rewrite.

## 5. Backend API changes (summary)

| Endpoint | Change |
|----------|--------|
| `GET /api/vault/tree` | `offset`/`limit`, `total`, `next_offset`; folders-first; batched manifest; `openable`, `size`; drop recursive `depth>1` fan-out (client always lazy-loads depth 1) |
| `GET /api/vault/file` | `413`/`415`; `generated_range`; `links` (resolved wikilinks); `backlinks_count`; `mtime` |
| `PUT /api/vault/file` | require `If-Match` for existing files; structured `409` body `{current_etag, current_content?}` to power the conflict dialog |
| `POST/PATCH/DELETE /api/vault/file`, `POST/DELETE /api/vault/folder` | new — CRUD (V2.6); atomic writes, trash + undo, link rewrite on rename |
| `GET /api/vault/resolve` | new — wikilink → note path |
| `GET /api/vault/backlinks` | new — notes linking to a path |
| `GET /api/vault/search` | cap `limit` at the route; return `snippet` |
| SSE `data_changed` | add `vault` resource after emit |

OpenAPI regenerated via `npm run generate:api`; no hand-typed responses across the seam (lesson 2026-10-14).

## 6. Decisions (confirmed 2026-10-16)

1. **CRUD:** the UI gets full create / rename / delete for notes and folders (V2.6). Tool-owned notes keep a protected generated region; renaming or deleting them is allowed with a "will be regenerated on next sync" warning. Deletes go to `.trash/` with Undo.
2. **Editor:** CodeMirror 6, lazy-loaded (chosen by the team lead's delegation to engineering).
3. **Viewport:** desktop-first; phone width is **not** required. Minimum supported width 768px.
4. **Concurrency:** single user, local. Keep etag checks as a safety net for the sync job writing concurrently, but **no** multi-user conflict features and no file watcher/SSE for external edits (V0.7 invalidation after sync is enough).

Still defaulted (not yet confirmed — shout if you disagree): wikilink forms `[[path.md]]` + `[[Title]]` (no `|alias`/`#heading` in v1); new deps `markdown-it`, `dompurify`, `codemirror`, `@tanstack/react-virtual`, `react-resizable-panels`, Shiki/highlight.js, all lazy; backlinks from DB if trustworthy, decided in a V1.3 spike.

## 7. Suggested improvements for the rest of the UI

Observed from the shell and shared components; each is a candidate follow-up plan, ordered by value.

1. **Global data-freshness policy.** `refetchOnWindowFocus: true` + `staleTime: 15s` is the same root cause as Vault bug C on any page with local state. Define per-resource stale times (`jobs` live via SSE, `vault`/`ontology` long) and rely on SSE invalidation. *(tiny, high impact)*
2. **Unsaved-changes guard as a shared hook** (`useDirtyGuard`) — reuse on Settings, Sources editor, Schedule, Cypher.
3. **Changes page:** `DiffView` is already shared — add "Open in Vault" deep links per changed note and unified/side-by-side toggle with sync-scroll; keyboard next/previous change.
4. **Command palette (Ctrl+K)** beyond note search: routes, run sync, cancel job, toggle theme, open notifications — Quick Open becomes the "Files" mode.
5. **Job Tray / Notifications:** group by job, collapse repeats, "view log" deep link; announce with `aria-live="polite"` (check against recent connection-toast work).
6. **Design-token audit:** pages use ad-hoc `rounded border border-[var(--border)]` and raw `<input>`; add `Panel`, `Toolbar`, `SearchInput` wrappers around weave components so dark/density preferences apply uniformly.
7. **Graph page:** lazy-load NVL (already worker-split), add empty/large-graph guard (cap nodes, progressive expand) to prevent the same main-thread lockups as the old Vault tree; keyboard-accessible node list alternative to the canvas (a11y: provide a table alternative).
8. **Sources/Schedule forms:** inline validation with field-level errors (zod is present), disable submit while pending, optimistic toasts with undo.
9. **Responsive shell:** verify AppShell sidebar collapse at <1024px and the notification flyout/Sheet at 768px; add Playwright viewport matrix to the existing route smoke test.
10. **Playwright visual + axe checks** for all routes in light/dark (gate in CI) — would have caught the "lockup" and "404" regressions listed in `lessons.md`.
11. **Self-hosted Artifakt font:** `index.css` falls back to local Segoe/Arial; `static/fonts/README.md` indicates the woff2 files are missing — typography is currently not the intended brand font.

## 8. Risks

| Risk | Mitigation |
|------|-----------|
| CM6 region locking has edge cases (paste across boundary, undo) | Transaction filter rejects any change touching the range; unit tests for paste/undo; server `422` stays as backstop |
| Virtualized tree breaks a11y | Follow WAI-ARIA tree pattern; axe + keyboard Playwright test before swapping |
| Bundle growth | Lazy chunks + size budget check in CI |
| SQLite WAL pragma move changes behaviour | Verify via `PRAGMA journal_mode` on a fresh DB in a test; keep `busy_timeout` per connection |
| URL-as-source-of-truth refactor regresses deep links | Playwright cases: deep link, reload, back/forward, close active tab |

## 9. Suggested order

`V0 → V1 → V2 → V3`, with V4 alongside. V0 alone should remove the "unresponsive" feeling (A, B, C, F, G, J); V1 removes the "raw text" feeling; V2–V3 deliver the polished workspace.
