# 34: UX spec: APIRipple shell and screens

Status: **proposed** · Visual direction: `.copilot/plans/APIRipple Authentication Dashboard.png` · Builds on [v3/22-ux-spec.md](../v3/22-ux-spec.md) and Copilot `DASHBOARD_UX` and `TAS_WORKFLOWS`
Components and tokens: [35-weave-shadcn-plan.md](35-weave-shadcn-plan.md)

## 1. Design goals

A user should answer four questions in seconds (Copilot):

1. **What am I monitoring?**
2. **What changed, and does it matter?**
3. **Is it healthy?**
4. **Where is the knowledge?**

The shell must stay usable with 1 domain and 3 sources, and with 10 domains and 300 sources.

## 2. Critique of the mockup

The mockup is a strong direction. Keep the three-pane master-detail layout, the dark near-black surfaces with a single yellow accent, the KPI strip, the 2×2 overview cards, the change-type pills paired with method and path, the breadcrumbs, and the global Ctrl K search. The table lists the changes v4 makes.

| # | Mockup | Issue | v4 |
|---|--------|-------|----|
| M-1 | The rail has **Domains** and **Sources**, and the secondary panel lists domains and sources again | Two navigation systems for one hierarchy | The rail has a single **Domains** entry. The secondary panel *is* the domain and source browser, shown only inside the Domains section and collapsible. |
| M-2 | There is no Vault or Library entry | Drops the product's most-used feature (notes, editor, Obsidian) | Add **Library** to the rail |
| M-3 | There is no review inbox | The core differentiator ([33](33-change-intelligence.md)) has no home | Rail **Changes** becomes the **Inbox**: watchlist tabs, plus an "All changes" view |
| M-4 | The source tabs "Sync configuration", "URLs (8)" and "Settings" overlap | Three places to configure one thing | Tabs are Overview · Changes · Documents · Graph · Runs · Settings. Settings has the sections Targets, Schedule, Policy and Advanced. |
| M-5 | **Save Changes** is the primary header button on a read-only overview | Ambiguous scope ("save what?"), and it competes with Run sync | Use the existing dirty **save bar** (v2/17), shown only when a form is dirty. **Run sync** is the primary action in the header. |
| M-6 | The "Content type: HTML Documentation" dropdown is editable | Changing the connector repurposes history ([30](30-copilot-review.md) CP-11) | Show the connector as a read-only badge, with a "Duplicate as new source" option |
| M-7 | "Sync mode: Full sync (recommended)" | Undefined. Every sync is already incremental (ETag). | Replace with **Scope**: whole source or selected targets. This is the existing `SourceScope`. |
| M-8 | "Documentation URLs" lists portal URLs with roles | Correct as a *target* list, but users must see what each URL resolves to | Each row shows role, URL, resolved count ("142 pages") and last check, with Test, Disable, Remove and a drag handle. Reorder also works from the keyboard. |
| M-9 | Added/Modified/Deleted pills only | These are operations, not impact | Show the operation pill **and**, when known, a risk badge (Breaking, May break, Compatible, Docs, Unclassified) |
| M-10 | Status dots are colour only (green or grey) | Fails WCAG 1.4.1 | Dot plus a tooltip plus a text label in the row's accessible name. Show a status word at wide widths. |
| M-11 | Yellow accent on tabs, nav and text | Yellow text on white fails contrast badly | The accent is a fill and indicator colour only. Text on the accent is black. In light themes, the active indicator uses `--brand-strong` ([35](35-weave-shadcn-plan.md) W1). |
| M-12 | "SS" avatar | Implies accounts | Local profile: display name, theme, shortcuts. No sign-in. |
| M-13 | Knowledge graph card on every source overview | The graph is an optional feature (`feature_graph`) and expensive on large sources | Show it only when the graph is enabled, as a bounded 1-hop neighbourhood (≤ 25 nodes), with a "View full graph" link |
| M-14 | Dark only | Many users work in light mode | APIRipple brand works in all schemes. By default the app follows the OS: **ADSK Light** in light mode, **ADSK Black** in dark mode. The HIG schemes stay selectable. |
| M-15 | Footer says "All systems operational" | Vague | Link to the Health popover: worker running, next run, failed sources (N), disk use |

## 3. Shell

```text
┌──────────────────────────────────────────────────────────────────────────────────┐
│ ◉) APIRipple  Know what changed…   [ Search domains, sources, endpoints…  Ctrl K ] ? ⚙ ◐ (SS)│
├────────────┬───────────────────┬─────────────────────────────────────────────────┤
│ ▣ Overview │ DOMAIN       [+]  │ Domains / Autodesk Platform Services / Auth…   │
│ ✉ Inbox  12│ [APS          ▾]  │ ┌────┐ Authentication  ● Active  [aps_toc]       │
│ ◎ Domains ▸│ ─ APS        26   │ │ 🔒 │ OAuth 2.0 authn and authz…  [Open docs]   │
│ 📚 Library │   Partner     5   │ └────┘ tags…                       [▶ Run sync] ⋮ │
│ ⟳ Runs     │   Internal    3   │ Last sync │ Next sync │ Docs │ Endpoints │ Δ 30d │
│ ✦ Explore  │ + Add domain      │ Overview  Changes  Documents  Graph  Runs  Settings│
│ ⚙ Settings │ SOURCES (26) [🔍] │ ┌ Recent changes ───────┐ ┌ Targets ───────────┐ │
│            │ ● Authentication  │ │ [Modified][May break] │ │ ⋮⋮ portal  /oauth/v2│ │
│            │ ● Data Management │ │ POST /auth…/token  2h │ │ ⋮⋮ portal  /scopes  │ │
│ APIRipple  │ ○ Reality Capture │ └───────────────────────┘ └────────────────────┘ │
│ v0.1.0 ●ok │   …               │ ┌ Schedule & health ────┐ ┌ Graph (1-hop) ─────┐ │
│ [Docs ↗]   │                   │ └───────────────────────┘ └────────────────────┘ │
└────────────┴───────────────────┴─────────────────────────────────────────────────┘
```

- **Rail** (weave `Sidebar` with collapsible groups, W5): Overview, Inbox (unread badge), Domains, Library, Runs, Explore (graph, Cypher, ontology, links, search), Settings. Collapses to icons; on mobile it becomes a `Sheet`.
- **Context panel** (`MasterList`, W6): shown for Domains, and for Library as the vault tree. It holds the domain select, a domain list with source counts, and a searchable source list with health dots. Width is resizable and remembered. It collapses with `[`.
- **Top bar:** brand lockup; global search (Ctrl K) scoped to the current domain, with an explicit "All domains" chip; help; settings; theme; profile.
- **Breadcrumbs** always: `Domains / <domain> / <source> / <tab>`.
- **Routes** (stable, deep-linkable):

  ```text
  /  /inbox[/:watchlistId]  /domains  /d/:domainId  /d/:domainId/s/:sourceId[/:tab]
  /library/*  /runs[/:runId]  /explore/{graph,cypher,ontology,links,search}  /settings/*
  ```

  Legacy routes (`/vault/*`, `/changes`, `/graph`, `/sources`, `/jobs`, `/schedule`) redirect.

## 4. Screens

| ID | Screen | Content | Primary action |
|----|--------|---------|----------------|
| UX4-1 | **Overview** (global) | KPI strip (domains, sources healthy/total, changes 7d with sparkline, breaking 30d, next run); domain cards (sources, last run, unread, health); "Needs attention" list (failed sources, stale, unreviewed breaking); activity feed | Review inbox |
| UX4-2 | **Inbox** | Watchlist tabs; `FilterBar` (domain, source, risk, operation, status, date); grouped change feed; detail drawer showing evidence (before/after diff, rule, detector, source link) | Review (save, reviewed, dismiss, insight) |
| UX4-3 | **Domain overview** | Entity header, KPI strip, source table (adapter, targets, schedule *with origin*, last success, warnings), recent changes, Sync all | Sync all |
| UX4-4 | **Source overview** | As in §3; header with adapter badge (read-only, M-6) | Run sync |
| UX4-5 | **Source settings** | Targets editor (M-8); schedule editor: Inherit / Off / Every N / Cron, timezone, next 3 runs, origin label; policy overrides with "Inherited from APS · Reset"; Advanced (vault subfolder read-only, archive) | Save bar |
| UX4-6 | **Add source wizard** | 1. Choose adapter (cards with plain-language coverage notes). 2. Targets. 3. **Validate and preview**: bounded, with candidate count, sample titles, hosts to allow (explicit consent). 4. Schedule and policy (inherit by default). 5. Review. The source is created **disabled** until preview passes. | Create |
| UX4-7 | **Add domain** | Name, ID (slug, locked after create), vault folder, description, tags, default schedule and policy. Also offers **Import APS catalogue** and **Import YAML**. | Create |
| UX4-8 | **Documents** (source) | `DataGrid`: title, kind, endpoints, last changed, vault link, source link; filter by kind | Open |
| UX4-9 | **Runs** | Per-source runs with stage timeline, metrics, errors by code, config snapshot (redacted) | Retry, cancel |
| UX4-10 | **First run** | Pick a workspace folder, then: **Import APS sources**, **Add a source**, or **Import config** (YAML). Explain domain vs. source vs. watchlist in context. No automatic sync. | Choose path |
| UX4-11 | **Settings** | Global defaults and ceilings (read-only), notifications and rules, AI (off), appearance (scheme, density, brand), workspace (paths, backup, migrate), about | — |

## 5. States and quality bars (from v3/22, unchanged unless stated)

- Every list distinguishes four states: not configured, not synced yet, no matches (with the filters shown), and failed (with error code and next action).
- Dates are relative, with absolute time in a tooltip and the timezone shown.
- Raw IDs are hidden except in a copyable details panel.
- **Accessibility:**
  - WCAG 2.2 AA; zero serious axe issues on every route (CI gate exists).
  - Journeys are tested with both mouse and keyboard (lesson 2026-10-22).
  - Risk and status are never shown by colour alone.
- **Performance:**
  - The existing bundle budget applies.
  - The context panel virtualizes lists over 200 rows.
  - The graph never loads unbounded: the API requires a scope.
