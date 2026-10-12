# 03 — UI/UX Modernisation Spec

Status: proposed · Audience (confirmed): internal devs & doc owners, with progressive disclosure for advanced tools · Scope: single-user localhost · Theme: light/dark/system · Responsive to tablet (≥768 px usable; ≥375 px non-broken).
Constraint: **stay on `@adsk/weave-shadcn` tokens and components.** Modern feel comes from hierarchy, density, iconography, motion, state design and flow — not from overriding tokens.

## 1. Review of the current UI (visual-validator view, from code — screenshots to confirm in P1)

What is there: flat 9-item sidebar without icons, a TopNav with only the product name, pages with no title, bare tables, text-only status, one themed palette (light-gray-medium), fonts that 404 (falls back to Arial), no responsive rules.
What works: consistent weave usage, command palette (Ctrl+K), 3-pane graph layout, graph error/retry pattern, `?focus=` deep link.
Why it feels dated: no page header/context, no icons or status colour, no empty/loading/error states, no feedback on actions, unexplained jargon, no first-run path, and the product's main value (what changed in the docs) is buried.

Baseline evidence to capture before work starts (Playwright, light+dark, 375/768/1024/1440): every route in empty DB state and populated state; these become the "before" set for visual validation (§9).

## 2. Design principles
1. **Value first** — answer "what changed in APS docs, and is the sync healthy?" within 5 s of opening.
2. **Guide, don't assume** — new users always see a next best action.
3. **Never silent** — every wait has feedback; every failure says what and what to do ([spec 02](02-job-progress-spec.md)).
4. **Progressive disclosure** — Cypher/Ontology/LOD live under "Explore › Advanced", with plain-language descriptions.
5. **Tokens only** — no raw hex/Tailwind palette colours; semantic tokens (`success`, `warning`, `destructive`, `info`, `primary`, `muted`…).
6. **Accessible by default** — WCAG 2.2 AA, keyboard complete, reduced-motion respected.

## 3. Information architecture

```
Monitor     Overview · Changes · Jobs
Explore     Graph · Search · (Advanced ▸ Cypher · Ontology)
Configure   Sources · Schedule · Settings
Footer      Theme toggle · Help & shortcuts · Version · Connection status
```
- Sidebar uses weave `Sidebar` groups with Lucide icons (Overview `LayoutDashboard`, Changes `GitCompare`, Jobs `ListChecks`, Graph `Network`, Search `Search`, Cypher `Terminal`, Ontology `Shapes`, Sources `Library`, Schedule `CalendarClock`, Settings `Settings`), collapsible to icon rail (persisted), becomes a `Sheet`/drawer <1024 px with a hamburger in TopNav.
- **Global search** (new, uses unused `/api/search`) in TopNav → `CommandDialog` (Ctrl/Cmd+K) merges: navigate, run actions, search entities/pages, recent items. Placeholder advertises `Ctrl K`.
- Routes: add `*` 404 page and a route-level error boundary. Each page sets `document.title`.
- `Breadcrumb` + page header on every page: **Title · one-line description · primary action(s)** (weave `Typography` h1, `Toolbar`).

## 4. App shell

- **TopNav**: [menu (mobile)] · product name · breadcrumb · global search trigger · **Job Tray** ([spec 02](02-job-progress-spec.md) §4.2) · theme menu · help.
- **StatusBar**: connection state (API / Neo4j as coloured `Status` dot + text), schedule next run (relative), last sync result. States use colour **and** icon/text.
- **Content**: `<main id="main">` + skip link; max-width 1280 px for list/dashboards (graph is full-bleed); `gap-lg` rhythm from spacing tokens.
- **Theme**: `ThemeProvider applyToDocument` (class on `<html>` so portals inherit); modes Light / Dark / System (maps to `hig-light-gray-medium` / `hig-dark-gray-medium` via `prefers-color-scheme`); optional density (medium/high) in Settings; persisted through existing `/api/ui-prefs` with `localStorage` for first-paint (inline script in `index.html` prevents flash).
- **Fonts**: ship Artifakt woff2 under `web/public/fonts` (so `/fonts/*` resolves in dev and the static bundle); verify with a build test that every `@font-face` URL returns 200. Fallback stack documented.
- **Icons**: Lucide only (dependency already present); 16 px in nav/buttons, 20 px in headers; no emoji.

## 5. First-run & onboarding (adoption)

1. **Welcome / setup checklist** on Overview when no completed sync exists (weave `Stepper`):
   1. *Choose sources* — preselect recommended (e.g. ACC, Data Management, Model Derivative); link to Sources.
   2. *Check vault location* — shows resolved `vault_dir`, "Open folder" hint, "Open in Obsidian" instructions.
   3. *Run first sync* — primary button with time estimate ("≈ 10–20 min for 3 sources"), runs with tray feedback.
   4. *Explore* (optional) — *Rebuild graph* → *Connect Neo4j* (guided, collapsible, "Skip — not required for sync").
   Progress persisted (`ui-prefs`), dismissible, re-openable from Help.
2. **Sample-data-free**: empty states always carry the action that fills them (see §7).
3. **Contextual help**: `Tooltip` + "Learn more" popovers on jargon (see glossary below); Help drawer with shortcuts, glossary, links to README/spec, and "What does this app do?" blurb (weekly sync → Markdown vault → change digests).
4. **Plain-language labels**: "Rebuild graph" → *Rebuild knowledge graph* (tooltip: "Re-derives entities and links from stored pages; no network"), "Push Neo4j" → *Publish to Neo4j*, "LOD view" → *Top-ranked nodes view*, "Reparse" → *Re-process stored pages*, "Control plane" removed.

Glossary entries: Sync, Snapshot, Change, Knowledge graph, Entity, Ontology, Neo4j mirror, Cypher, PageRank (importance), Vault.

## 6. Page specifications

### 6.1 Overview (home)
Top to bottom:
1. **Health hero** (`Card`): sync status (✓ Healthy / ⚠ Needs attention / ● Running), last successful sync (relative `Timestamp`), next scheduled, vault location, success ratio. Primary button **Run sync** (or progress card when running).
2. **KPI tiles** (4, proper `Tile` usage: label, value, delta vs previous run): Pages tracked · Changes (last run) · Entities in graph · Sources enabled. Click-through to the relevant page. Skeleton on first load only.
3. **Recent changes** (top 5 from latest run, grouped by type with `Badge`: added/removed/modified, link "View all") — surfaces the product's main value.
4. **Recent runs** (sparkline-free table: time, status badge, pages, changes, duration) — uses currently unused `runs`.
5. **Coverage by API**: sortable table with proportion bars; "Show all" instead of silent 20-row truncation.
6. **Alerts** (`Banner`s with actions): graph out of date → *Rebuild*; Neo4j not configured → *Set up*; last run partial/failed → *View log*.

### 6.2 Changes
Master-detail: filters (run/date range, change type, API, text search `SearchInput`), grouped by run with sticky headers, `Badge` per type, entity name links to Graph focus + portal link, expandable `detail` diff (before/after). Server pagination (`Pagination`), URL-synced filters, "Export as Markdown digest". Empty state: "No changes yet — changes appear after the second sync."

### 6.3 Jobs
Per [spec 02](02-job-progress-spec.md) §4.2.5: table + detail drawer with logs, retry, cancel; filters by kind/status; auto-updates via SSE.

### 6.4 Graph explorer
- Keep canvas mounted; loading/expanding = overlay; errors = banner above canvas.
- **Toolbar** (`Toolbar`): search node (uses `/api/search`), type filter chips, "Top-ranked / Neighbourhood / Path" mode switch (exposes unused `/api/graph/neighborhood`, `/api/graph/path`), fit, zoom, layout toggle, legend toggle, "Rebuild / Publish" buttons with job state.
- **Legend** by node type (token-mapped colours, plus shape/ icon for colour-blind safety), node size by PageRank, edge captions only on hover/selection.
- **Inspector**: header with type icon + name, key facts, properties (JSON-aware renderer, copyable), **neighbours list grouped by relation** (also the keyboard-accessible alternative to the canvas), actions: *Expand*, *Open docs* (portal), *Open in vault*, *Copy Cypher*.
- **Table view toggle** (accessible alternative listing nodes/edges).
- Setup-state when Neo4j unreachable (no raw JSON): `EmptyState` with numbered steps — 1. Set password (Settings link) 2. `docker compose up neo4j` copy-button 3. *Publish to Neo4j* — with live "Check connection" button.
- Deep link `?focus=` highlights + centres; selection in URL via `replace`.
- Resizable panels persisted; collapsed on <1024 px (inspector → bottom Sheet).

### 6.5 Search (new)
Full-page results from FTS (entities + pages), grouped, with highlights; reachable from TopNav/palette. Query is escaped server-side (B-M13).

### 6.6 Cypher (Advanced)
- Banner: "Read-only console for power users", link to schema reference.
- Editor in `--font-mono`, `Ctrl+Enter` runs, `Esc` cancels; schema sidebar (labels/relationship types/properties from ontology); **named examples** with distinct labels ("Top 10 endpoints by PageRank", "Endpoints needing scope X"); query history (localStorage, last 20) and copy.
- Result: row count, elapsed time, truncation notice ("showing 500 of more"), proper value rendering (nodes/relationships/lists/null), columns from union of keys, copy as CSV/JSON; empty-result and error states (`role="alert"`, friendly message from backend error code).

### 6.7 Ontology
Cards/table of node types with colour swatch (`Badge`, not coloured text), counts, description, properties, and relation types; optional small meta-graph. "Advanced" label and one-paragraph explanation.

### 6.8 Sources
Table with enable `Switch` (optimistic), title, id, page count, last fetched, last validate result badge (persisted); row actions menu (Validate, Edit, Delete with `AlertDialog`); **Add source** (`Dialog`, form with zod validation, TOC URL probe). Empty state: "No sources — add one or restore defaults." Fixes id regex (B-M12).

### 6.9 Schedule
Explicit mode `ToggleGroup` (Every N hours / Cron); `react-hook-form` + zod; human-readable preview ("Every Monday at 03:00 — next: Mon 13 Oct 03:00, then …") with local timezone; dirty-state "Save / Discard"; invalid cron inline error; enabled switch with confirmation text; "Run now" button.

### 6.10 Settings
Tabbed (`Tabs`): General (paths, concurrency, threshold), Neo4j (URI, user, password w/ "Test connection"), Appearance (theme, density), Notifications (browser notifications), Maintenance (Re-process stored pages, Rebuild graph, Exports with format descriptions and job-backed download), About. Fields show source badge ("from env — locked" / "from file"), validation ranges, "Restart required" banner where applicable, never expose secrets (masked, write-only).

## 7. State design catalogue (applies to every data view)

| State | Pattern |
|-------|---------|
| First load | Skeleton matching final layout (no layout shift) |
| Refetch | No skeleton; subtle top `Progress`/spinner in header |
| Empty (new) | `EmptyState`: illustration-free icon, 1-line why, **primary action** |
| Empty (filtered) | "No results for filters" + *Clear filters* |
| Error | `Banner variant=error`: message, hint, *Retry*, *Copy details* (no raw JSON/stack) |
| Offline/API down | Global persistent Banner, content dimmed not removed |
| Pending mutation | Button spinner + disabled + `aria-busy` |
| Success | Toast or inline check ≤ 2 s |
| Destructive | `AlertDialog` naming the target and consequence |

## 8. Visual language (within weave tokens)
- **Type scale**: h1 `--font-size-xl` 600 weight; section titles `lg`; body `md`; meta `sm/xs` in `foreground-muted`. Use `Typography` rather than ad-hoc `text-*`. Numbers in tiles use tabular figures.
- **Spacing**: tokens `xxs…xxl`; page padding `lg`; card padding `md`; section gap `lg`; 8-px rhythm. Touch targets ≥ 44 px on tablet (`Button` size `lg` in `<1024`).
- **Elevation/borders**: `Card` + `divider-lightweight`; avoid shadows other than popovers; weave radii (0–4 px) retained — modern feel from whitespace, not radius.
- **Colour**: `primary` for the single main action per view; semantic tokens for status; chart/graph categorical palette defined once as tokens-derived map with ≥3:1 contrast against both themes; ontology colours via swatch + label, never as text colour.
- **Motion**: 150–200 ms fade/slide for drawers, toasts, tray; `transform/opacity` only; skeleton shimmer disabled under `prefers-reduced-motion`.
- **Z-index scale** from weave layers; no custom values.
- **Density**: tables default to compact (`high` density optional), sticky headers.

## 9. Accessibility checklist (WCAG 2.2 AA)
- Landmarks (`header`, `nav`, `main`), one `h1` per page, skip link, `document.title` per route.
- Visible focus ring (`ring` token) on all controls incl. graph toolbar; logical tab order; sheet/dialog focus trap + restore.
- Contrast ≥ 4.5:1 text / 3:1 UI in both themes (verify with axe + manual on graph colours, badges).
- Status never colour-only (icon + text); graph has table alternative and keyboard-navigable neighbour list.
- Forms: `FormControl` labels, `aria-describedby` errors, error summary on submit.
- Live regions for toasts/progress; `prefers-reduced-motion`; text resize to 200 % without loss.
- Keyboard shortcuts documented (`?`): `Ctrl K` palette, `g o/c/j/g` go-to, `Ctrl Enter` run query, `Alt J` job tray, `/` focus search.

## 10. Responsive behaviour

| Width | Behaviour |
|-------|-----------|
| ≥1280 | Full sidebar, 3-pane graph, 4-up KPI tiles |
| 1024–1279 | Sidebar icon-rail optional, 2-pane graph (inspector as side Sheet) |
| 768–1023 | Sidebar hidden → drawer; KPI 2-up; tables wrapped in horizontal scroll with sticky first column; graph full-width with bottom-sheet inspector |
| 375–767 | Non-broken read-mostly layout: single column, tray collapses to icon + progress ring, graph shows table view by default |

## 11. Engineering plan (frontend)

1. **Foundation**: fonts, `ThemeProvider applyToDocument` + switcher, `api()` `ApiError`, React Query defaults, `JobEventsProvider`, `useJobAction`, `PageHeader`, `StateBoundary` (loading/empty/error), `EmptyState`/`Banner` presets, route titles, 404 + error boundary, remove dead deps (`recharts`, unless §6.1 sparklines adopted), fix `composite`/`noEmit`.
2. **Shell**: grouped icon sidebar, collapse/drawer, TopNav (breadcrumb, search, tray, theme, help), StatusBar upgrades, command palette v2.
3. **Pages in value order**: Overview+onboarding → Jobs/Tray → Changes → Graph → Sources/Schedule/Settings → Search/Cypher/Ontology.
4. **Quality**: Vitest + Testing Library + MSW for hooks/pages; Playwright e2e (first-run flow, run-sync with mocked SSE, cancel, offline), axe-core on all routes, visual snapshots.
5. Build output continues to `source/tas_sync/web/static`; CI checks that the committed bundle matches `npm run build` (or stop committing bundle — decision in roadmap).

## 12. Visual validation protocol (acceptance)
For each route × {light, dark} × {375, 768, 1024, 1440} × {empty, loading, populated, error}:
1. Describe observed screenshot first (no assumptions from code).
2. Verify: page header present; token-only colours (lint: no `#` hex / `text-red-*` etc. in `web/src` outside token map); contrast measured; focus ring visible via keyboard walk; no horizontal scroll; no layout shift when data loads (CLS < 0.05); fonts loaded (computed font-family = Artifakt); portals match theme.
3. Fail on any "different but not better" — compare against the "before" set and §2 principles.
4. New-user test (5 users, think-aloud): can reach "first sync running" in < 3 min unaided; can find latest changes in < 30 s; SUS ≥ 80.
