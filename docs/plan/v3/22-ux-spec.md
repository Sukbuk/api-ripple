# 22 — UX spec v3: information architecture, first run, key screens, standards

Status: **proposed** · Inputs: [findings/ux.md](findings/ux.md), [findings/frontend.md](findings/frontend.md), [findings/graph.md](findings/graph.md), v2 [12-ui-ux-spec.md](../v2/12-ui-ux-spec.md) (component and adapter architecture still valid).
Design system: weave-shadcn tokens and components (fixed upstream where noted).

## 1. Who it's for and what they come to do

| User | Comes to… | Today's blocker |
|------|-----------|-----------------|
| APS developer / solutions engineer | "What changed in the APIs I use since last week, and does it break me?" | Changes shows only legacy page rows; no severity (PIPE-5, UX-4) |
| Same, daily | "Open the reference for endpoint X, add my notes" | Dialogs reject mouse input (UX-1); search covers 5 notes (VAULT-11) |
| Team lead | "Get a digest of breaking changes for our APIs" | No notifications; digests overwrite (VAULT-8) |
| AI agent (via MCP) | "Find the endpoint/scope/change" | No agent access ([23](23-agents-and-ai.md)) |
| Owner / admin | "Is the sync healthy? Set it up once and forget it" | Health is misleading (UX-2); schedules can silently stop (PLAT-5) |

**Product promise (shown on Home for new users):** *"tas-sync keeps an offline, searchable copy of the APS docs you choose, tells you what changed and how risky it is, and lets you add your own notes, all in your Obsidian vault."*

## 2. Information architecture

Five destinations, ordered by frequency of use. Settings sits in the sidebar footer. Optional modules appear only when enabled.

| # | Destination | Replaces | Contains |
|---|-------------|----------|----------|
| 1 | **Home** | Overview | Health line, what's new since your last visit, watchlist changes, next run, attention items |
| 2 | **Changes** | Timeline | Change feed by run/interval, severity grouping, diff viewer, digests and exports |
| 3 | **Library** | Files (Vault) | Vault workspace: tree, tabs, reader/editor, inspector (versions, backlinks, relationships), search |
| 4 | **Sources** | Sources, Add from URL | API catalogue, add by URL, scopes, per-source health and sync |
| 5 | **Activity** | Activity/Jobs, Schedule | Runs and jobs (one list), schedule, logs, queue |
| — | Explore (optional) | Graph, Links, Ontology, Cypher | Question-driven relationship views ([§4.6](#46-explore-optional)); Cypher only when Neo4j is enabled |
| ⚙ | Settings | Settings | General, Vault, Notifications, Agents (MCP), AI (optional), Appearance, Maintenance, About |

- **Search** is global: `Ctrl K` opens one palette with tabs for *Notes · Endpoints · Changes · Commands*. A dedicated results page is reached from the palette's "See all".
- **Top bar** (labelled): breadcrumb · global search field (with `Ctrl K` hint) · job status chip ("Syncing ACC — 51%") · notifications bell · help. The theme control moves to Settings → Appearance plus the palette command "Toggle theme".
- **One primary action per screen.** "Sync now" lives on Home (when stale) and on Sources rows; it is removed from the sidebar footer.
- **Route map:** keep old URLs as redirects for one release (`/vault/*` → `/library/*`, `/jobs` → `/activity`, `/schedule` → `/activity/schedule`, `/graph` → `/explore/graph`).

## 3. First run

Shown when no sources are configured or no successful sync exists. It can be resumed, and every step is skippable except step 2.

```
┌ Welcome to tas-sync ─────────────────────────────────────────────── Step 1 of 4 ┐
│ Keep an offline, searchable copy of the APS docs you use, see what changed,     │
│ and add your own notes — in your Obsidian vault.                                │
│                                                                                 │
│ Where should notes go?                                                          │
│ [ C:\Users\me\Documents\APS Vault           ] [Browse]   ✓ Obsidian vault found │
│ ⚠ Deep paths may exceed Windows' 260-character limit here — we'll shorten them. │
│                                                                   [Continue →]  │
└─────────────────────────────────────────────────────────────────────────────────┘
┌ Choose APIs ───────────────────────────────────────────────────── Step 2 of 4 ┐
│ [Search APIs…                     ]   Or paste a docs URL: [https://aps…   ]   │
│ ☑ Data Management API          312 pages   ☐ Viewer                1,890 pages │
│ ☑ Model Derivative API         140 pages   ☐ Forma APIs (ACC)       1,105 pages │
│ ☑ Authentication (OAuth)        41 pages   ☐ Data Exchange .NET SDK 3,600 pages │
│ … 26 APIs from the APS catalogue · Selected: 3 APIs · ~493 pages · ~3 min      │
│                                                       [← Back]  [Continue →]   │
└─────────────────────────────────────────────────────────────────────────────────┘
Step 3: Schedule (Weekly · Mon 07:00 ▾) · "Run even when the dashboard is closed" ☑ (OS task)
        Notify me about: ☑ Breaking changes ☐ All changes · Channel: In-app ▾ [+ Teams/Email]
Step 4: First sync — live progress per API → "Done: 493 notes. [Open Library] [See what's new]"
```

The catalogue comes from the CDN or the official routing table, with page counts from the TOC (PIPE-7 title handling applies). The same wizard is available as `tas-sync init` in the CLI ([24 §2.2](24-production-readiness.md#22-first-run-tas-sync-init)).

## 4. Key screens

### 4.1 Home

```
┌ Home ───────────────────────────────────────────────────────────────────────────┐
│ ● Up to date · last sync today 07:02 · next Mon 07:00            [Sync now]    │
│   (or) ● 2 sources failed in the last run — Forma, Tandem   [View] [Retry]     │
├─────────────────────────────────────────────────────────────────────────────────┤
│  3 breaking    12 additive    41 docs        since your last visit (Oct 15)     │
│  ─────────────────────────────────────────────────────────────────────────────  │
│  BREAKING  Data Management · GET projects/:id/folders  · field `attributes.x`   │
│            removed from response 200                         [Diff] [Open note] │
│  BREAKING  ACC Issues · POST issues · `assignedToType` now required  [Diff] [Open] │
│  ADDITIVE  Model Derivative · new endpoint GET …/thumbnail             [Open]   │
│  [See all changes →]                                                            │
├──────────────────────────────┬──────────────────────────────────────────────────┤
│ Watchlist (4)                │ Needs attention                                  │
│ ★ POST issues        changed │ • 2 vault conflicts — notes edited in Obsidian   │
│ ★ OSS signed uploads  —      │ • 24 new pages in Vault Data API (pending sync)  │
│ [Manage]                     │ • Content format update available (reparse)      │
└──────────────────────────────┴──────────────────────────────────────────────────┘
```

- Stat values are large and labels small (UX-6). Severity colours use semantic tokens, always paired with a text label.
- Optional-feature banners (Neo4j and similar) never appear here.

### 4.2 Changes

```
┌ Changes ─────────────────────────────────────────────────────────────────────────┐
│ [Since last visit ▾] [All APIs ▾] [Severity: Breaking, Additive ▾] [Search…]  ⤓ │
│ ☐ Show format-only changes (12,041 hidden)                                       │
├───────────────────────────────────────┬──────────────────────────────────────────┤
│ Run #42 · Oct 21 · 3 APIs             │ POST issues — ACC Issues                 │
│ ▸ BREAKING (2)                        │ BREAKING · run #42 · announced ✓ (Oct 20)│
│   POST issues · field now required  ◂ │ request.body.assignedToType              │
│   GET folders · field removed         │  required: false → true                  │
│ ▸ ADDITIVE (5)                        │ [Semantic] [Text diff] [Side by side]    │
│ ▸ DOCS (34)                           │ ┌ v17 (Oct 14) ──────┬ v18 (Oct 21) ─────┐ │
│ Run #41 · Oct 14 · 1 API              │ │- assignedToType  o │+ assignedToType R │ │
│ ▸ ADDITIVE (1)                        │ └────────────────────┴──────────────────┘ │
│ [Load more]                           │ [Open note] [Copy as Markdown] [Explain*]│
└───────────────────────────────────────┴──────────────────────────────────────────┘
* Explain appears only when AI is enabled (23 §5).
```

- Cursor pagination; URL holds all filters (deep-linkable); keyboard `j/k` to move, `Enter` to open.
- The diff is CodeMirror merge view with version pickers (FE-14). Semantic items link to the field path in the note.
- Export: digest (Markdown/JSON) for the current filter, as a POST job plus a download.
- "Announced ✓ / silent" badges come from changelog correlation ([25](25-roadmap.md) M6).

### 4.3 Library (vault workspace)

```
┌ Library ────────────────────────────────────────────────────────────────────────────┐
│ [Search notes, endpoints…            ]                       [+ New note] [⋯]      │
├──────────────┬─────────────────────────────────────────────┬─────────────────────────┤
│ ★ Pinned     │ POST issues                ACC › Issues › … │ Properties  Versions   │
│ ⟳ Recently   │ [Read] [Edit my notes] [Split]   Open in Obsidian ↗ │ Backlinks  Relations │
│   changed    │ ┌ Generated · read-only (synced Oct 21) ────┐│ scopes: data:write     │
│ APS/         │ │ # POST issues                              ││ method: POST           │
│  ▸ ACC       │ │ …                                          ││ versions: v18 (Oct 21) │
│  ▸ Data Mgmt │ └────────────────────────────────────────────┘│   v17 (Oct 14) [diff] │
│ Notes/       │ ## My notes                                  ││ Relations:             │
│ _Changes/    │ Use assignedToType=user for …               ││  needs ID from: GET …  │
└──────────────┴─────────────────────────────────────────────┴─────────────────────────┘
```

- The generated region is visibly read-only, with a label (not just a disabled editor). Editing goes to "My notes" (the user region) by default. This follows from FE-1/FE-2 (editor per file, marker-derived protected ranges).
- The landing state shows pinned and recently changed notes, not an empty pane (UX-6).
- Tree: virtualised, lazy, with change badges (new/changed/conflict). Folders `_Changes`, `_Meta` and `_Archive` are collapsed under "System" by default.
- The inspector has **Versions** (history with diff links), **Backlinks**, **Relations** (scopes, IDs, SDK wrappers), and **Properties**.
- "Open in Obsidian" uses an `obsidian://open?vault=…&file=…` URI.
- CRUD for user notes: create anywhere under user folders, rename and move (with link update), delete to trash with undo. Weave dialogs only, no `window.prompt` (FE-11).

### 4.4 Sources

```
┌ Sources ──────────────────────────────────────────────── [+ Add API] [Add from URL] ┐
│ API                         Scope            Pages   Last sync      Status   Actions │
│ Data Management API         Whole            312     today 07:02    ● OK     ⟳  ⋯   │
│ Forma APIs (ACC)  ⓘ renamed Subtree: Issues  96      today 07:02    ● OK     ⟳  ⋯   │
│ Vault Data API              Whole            108/132 5 days ago     ● 24 new ⟳  ⋯   │
│ Tandem Data                 Whole            210     failed         ● Error  ⟳  ⋯   │
└──────────────────────────────────────────────────────────────────────────────────────┘
```

- **Add from URL:** paste → adapter resolves → preview (API, scope kind, page count, first pages) → *Add to sources* or *Sync once*. Validation is inline, and state resets on each input (UX-7).
- **Destructive actions show a plan preview:** disabling or removing a source shows "keep notes / archive N notes" (VAULT-13). A sync whose plan archives more than 20 notes asks for confirmation (VAULT-2).
- Upstream title renames show an info badge and a "Rename folder" action (PIPE-7).

### 4.5 Activity

One list of runs and jobs: kind, scope, outcome, per-source sub-outcomes, duration, changes. It has filters and a detail sheet (phases, logs, plan applied, retry). Above the list:

- the schedule (next run, catch-up policy, OS task status);
- the queue.

A cancelled run shows **Cancelled**, never Failed (PLAT-8).

### 4.6 Explore (optional)

Explore starts from a question or an entity, not a global hairball (GRAPH-7):

- **Scope matrix:** endpoints × scopes for selected APIs, with a "which scopes do I need for these endpoints?" calculator.
- **Resource map:** resources and the endpoints that operate on them.
- **ID provenance:** "to call X you need an ID from Y".
- **Change impact:** a selected change → affected endpoints, SDK wrappers, notes with my notes.
- **Graph canvas** for a selected entity's 1–2-hop neighbourhood. It has a table alternative for accessibility, and incremental layout that preserves positions.
- **Cypher console** only when Neo4j is enabled and reachable. It is hidden otherwise, with no "offline" banners.

## 5. Visual system rules (weave tokens)

| Rule | Detail | Fixes |
|------|--------|-------|
| Z-index scale | `--z-base 0 · --z-sticky 10 · --z-popover 50 · --z-overlay 1000 · --z-modal 1001 · --z-toast 1100`; dialog content always above its overlay | UX-1 |
| Contrast | Muted text ≥ 4.5:1 in light and dark; secondary UI ≥ 3:1; severity colours paired with labels | UX-5 |
| Focus ring | 2 px solid, ≥ 3:1 against adjacent colours, offset 2 px, never alpha 0.35 | UX-5 |
| Stat tiles | Value `--font-size-2xl` semibold; label `--font-size-sm` muted; optional delta | UX-6 |
| Surfaces | One elevation level per region: page → panel. No cards inside cards; dividers instead | UX-6 |
| Toolbars | Icon + text label at ≥ 1024 px; icon-only below that with tooltip + `aria-label` | UX-6, FE-8 |
| Tables | Numbers right-aligned and tabular; sticky header; row activatable via keyboard (`Enter`) | FE-8 |
| Empty states | Say what the state means and give the next action; never blame the user | UX-4 |
| Fonts | Ship the Artifakt files or use the system stack with no `@font-face` 404s | FE-19 |

## 6. Interaction standards

- **Dialogs:** weave Dialog/AlertDialog only. They work with mouse and keyboard, focus the first field, return focus on close, close on `Esc`, and have a name (`aria-labelledby`).
- **Feedback:** inline errors next to the cause. Toasts only for background events (job finished, connection). Every toast is also in the notifications flyout. Error UI appears within 1 s (no silent retries on user actions).
- **Loading:** skeletons only after 300 ms; keep previous data while refetching (no layout shift).
- **Destructive actions:** preview the plan, confirm with the count, undo where possible (trash restore, archive restore).
- **Shortcuts:** one registry that ignores editable targets (FE-18) and generates the help sheet. `Ctrl K` palette, `Ctrl P` quick open (overriding print only inside the app shell), `Ctrl S` save, `?` help (outside editors), `j/k` in lists.
- **URL state:** every filter, tab, selection and diff pair lives in the URL; refresh and back/forward restore the view.
- **Time:** relative times with absolute tooltips, in the user's timezone; ISO in exports.

## 7. Accessibility standard

WCAG 2.2 AA. CI gate: 0 serious/critical axe violations on every route and overlay in both themes ([24 §6](24-production-readiness.md#6-quality-gates-definition-of-done)). Manual per release: keyboard-only journeys (add source, review change, edit note), screen-reader smoke (NVDA on Windows), 200% zoom reflow, reduced motion.

## 8. Performance budgets

| Budget | Target | Today |
|--------|--------|-------|
| Entry JS (gzip) | ≤ 150 KB | ~909 KB on every route (FE-4) |
| Any route JS (gzip) | ≤ 400 KB | Exceeded on every route |
| Route LCP on fixture | ≤ 1.5 s | Graph settles in 13.5 s |
| Interaction latency (tree expand, tab switch) | ≤ 100 ms | Rename 8.1 s, open largest index note 29 s (VAULT-12) |
| Status/health call | ≤ 50 ms (cached) | 2.1–4.4 s (PLAT-14) |

## 9. UI quality gates (summary; detail in 24 §6)

- Journey e2e on the fixture server with **mouse** interaction, plus a keyboard-only variant.
- Fail on any console error or unexpected 4xx/5xx; axe gate; screenshot baselines reviewed on change.
- Component tests with mocked typed API for every page state (empty, loading, error, partial, success).
