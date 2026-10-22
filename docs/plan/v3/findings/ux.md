# Findings — Live UX journeys, visual design & accessibility

> Source: v3 audit, 2026-10-21/22, commit a7645a7 (branch feat/graph-update). Run against sandbox copies of the real data with Playwright (Chromium, 1440×900 unless noted).
> **Partial audit.** The two live-UX audits (journeys, visual and accessibility) were cut short by a usage limit before writing reports. These findings come from their saved outputs:
> - Journey logs: J2 Add-from-URL / sync / cancel; J3 Changes; dialogs; route tour.
> - axe results: 48 scans covering 24 routes and overlays, light and dark.
> - Keyboard, focus, reflow, error-timing and dialog hit-test probes.
> - Screenshots, reviewed by the coordinator on 2026-10-22.
>
> Not completed: J4 Vault editing end-to-end, J5 search quality, J6–J8 in full, a 768-px layout review, and wireframes (those are in [22-ux-spec.md](../22-ux-spec.md)). Screenshots were captured in the audit sandbox and are not committed.

## Summary

- **Mouse users can't use any modal dialog.** The weave-shadcn dialog overlay is stacked *above* the dialog content, so clicks land on the overlay and close the dialog. This affects Add from URL, the scope editor, delete confirmations, the command palette and Vault Quick Open. Keyboard use works, which is why the e2e suite still passes (UX-1).
- **The Overview tells users the system is healthy when it isn't**: "HEALTHY" next to "Success ratio: 4%" and two failed runs (UX-2).
- **The first screen doesn't explain the product or the next step.** It shows 13 nav items in 6 groups, two "Run sync" buttons, and an optional Neo4j warning as the top banner (UX-3).
- **"What changed?" can't be answered.** Every stored change is a page-level legacy row, filters are truncated to "All…", the empty state blames the user ("run a second sync"), and the digest export has no link (UX-4).
- **Accessibility fails WCAG 2.2 AA broadly:**
  - 661 contrast failures across 46 of 48 scans, because the muted text token is 4.47:1.
  - 58 unnamed buttons (critical).
  - 12 unlabeled inputs.
  - Resize handles missing required ARIA.
  - Low-visibility focus rings (UX-5).
- **Feedback is slow:** error UI takes about 3.3 s to appear on every page, health polling takes 2–4.4 s, and six font requests 404 on every load (UX-7, UX-8).
- **Good:** the connection-lost toast and recovery, job progress in the tray and the tab title (`(51%) sync · TAS Sync`), cancel taking effect within about 6.5 s, a working skip link, and no horizontal overflow at 200% zoom on most pages.

## Index

| ID | Severity | Title | Effort | Verified |
|----|----------|-------|--------|----------|
| UX-1 | Critical | Dialog overlay sits above dialog content; mouse interaction impossible | S | ✓ weave dist + Playwright |
| UX-2 | High | Health status and KPIs misrepresent the system state | S–M | ✓ screenshot |
| UX-3 | High | Information architecture and first screen don't explain the product or next step | M | ✓ screenshots |
| UX-4 | High | Changes view can't answer "what changed" | M (with PIPE-5, FE-6, FE-14) | ✓ journey J3 |
| UX-5 | High | WCAG 2.2 AA failures across the app | M | ✓ axe ×48 |
| UX-6 | Medium | Visual hierarchy: inverted KPI emphasis, box-in-box cards, unlabeled icon toolbars, empty landing states | M | ✓ screenshots |
| UX-7 | Medium | Error and feedback latency; stale toasts and previews in Add from URL | S–M | ✓ probes; preview staleness *(to verify)* |
| UX-8 | Medium | Perceived performance: slow health polling, font 404s, slow ontology/graph | S–M | ✓ network logs |
| UX-9 | Low | Graph style warnings (8-digit hex colours ignored by Cytoscape); custom wheel sensitivity | S | ✓ console |
| UX-10 | Low | Progress labels don't match the work ("Discover sources 0/26" for one source; phases that never run) | S | ✓ journey J2 |

## Critical and High

### UX-1 [Critical] Dialog overlay sits above dialog content; mouse interaction impossible

**Evidence:**
- In `web/node_modules/@adsk/weave-shadcn/dist/weave-shadcn.es.js` (vendored 1.1.0), the dialog overlay class is `fixed inset-0 z-[10001] bg-[var(--modal-overlay)]` and the dialog content is `fixed left-1/2 top-[128px] z-[1001] …`.
- Hit-tests at the dialog centre and on its input return the overlay `DIV`, not the dialog (`hitIsInsideDialog: false`), for Add from URL, Vault Quick Open and others.
- Playwright: `<div … z-[10001] …> intercepts pointer events`; the click timed out after 57 retries.
- Command palette: a mouse click on an item closes the palette without navigating, while keyboard Enter navigates.
- Sheets (help drawer, `z-50`) are unaffected.

**Impact:** every confirmation and form in a modal is unusable with a mouse, including adding sources, scope editing, delete confirmations, Quick Open and conflict resolution. Users experience the app as broken.

**Root cause:** a z-index regression in the R5 weave-shadcn 1.1.0 fork (`DialogOverlay` raised to 10001 without raising `DialogContent`). Tests drive dialogs by keyboard, so the existing suite passed.

**Fix:**
1. Upstream: fix the weave `Dialog`/`AlertDialog`/`Command` dialog stacking. Content must sit above the overlay; use one z-index scale token (`--z-overlay`, `--z-modal`, `--z-popover`, `--z-toast`).
2. Re-vendor the tarball.
3. Until then, add an app-side CSS hotfix (`[data-slot="dialog-content"] { z-index: 10002 }`).
4. Add a Playwright test that **clicks** into every dialog's first input and primary button.

**Verify:** a dialog click-through e2e test for each dialog; axe passes for each overlay.

### UX-2 [High] Health status and KPIs misrepresent the system state

**Evidence (Overview, real-data sandbox):**
- "Sync health: **HEALTHY** · Last success: 5 days ago · Success ratio: 4%".
- Recent runs: one SUCCESS (261 pages) followed by two FAILED (0 and 890 pages).
- The "Pages tracked" tile shows 7,442, which includes 1,148 stale rows (PIPE-3); the live TOCs have 6,322 leaves.
- In the recent-runs table, "Pages" equals "Changes" on every row.

**Impact:** users can't trust the dashboard. The most important signal ("is my vault current?") is wrong.

**Fix:**
- Compute health from typed run outcomes and per-source freshness (PIPE-10, PLAT-8):
  - 🟢 all sources succeeded within the schedule window;
  - 🟠 partial or stale sources;
  - 🔴 last run failed or the data is older than 1.5× the schedule.
- Explain the status in one line ("2 sources failed in the last run — view").
- KPI tiles show current pages (from the latest discovery), changed pages, breaking changes since the last visit, and sources needing attention.
- Fix the runs table columns (pages processed vs changes).

**Verify:** a component test per health state; e2e with fixture runs (success / partial / failed / stale).

### UX-3 [High] Information architecture and first screen don't explain the product or next step

**Evidence (screenshots):**
- The sidebar has 13 items in 6 groups (Home, Vault, Changes, Sync, Explore, Settings). "Files" and "Timeline" are the labels for Vault and Changes. Search sits under Explore next to Cypher and Ontology.
- Two primary "Run sync" buttons appear (header and sidebar footer).
- The top banner on Overview is "Neo4j not connected — Optional…", which is the most prominent element for a feature most users don't need.
- The top bar shows an unlabeled dot, "Ctrl K", "No active jobs", a bell, a sun and another dot.
- There is no statement of what the tool does, or the first next step, for a new user.

**Impact:** new users don't know where to start; existing users hunt for the two things they come for (what changed, open the note).

**Fix:** the IA and first-run flow in [22-ux-spec.md §2–3](../22-ux-spec.md):
- Five primary destinations: **Home, Changes, Library (vault), Sources, Activity**. Settings goes in the footer and Explore is optional.
- One primary action per screen.
- Optional features hidden until enabled (GRAPH-7).
- A labelled top bar.

**Verify:** a 5-task first-use test, success without help in under 5 minutes (doc 14 R7 criterion, still unmet).

### UX-4 [High] The Changes view can't answer "what changed"

**Evidence (journey J3):**
- Summary: "Total changes 7,444 · Breaking 0 · Categories 1". Every row is `PAGE` (mostly changelog pages).
- Filter dropdowns render as "All…" (truncated labels).
- Filtering to *Endpoint* or *Breaking* shows "No changes in this interval — run a second sync to see diffs" even though 13 runs exist.
- There is no change-search textbox (the probe's `Search changes` lookup timed out; only "Search pages…" exists).
- "Export run digest" has no `href`.
- Unified and side-by-side diffs aren't real diffs (FE-14), and only 40 rows are reachable (FE-6).

**Root cause:** mainly data (PIPE-5: no semantic changes recorded), plus UI gaps.

**Fix:** the Changes redesign in [22 §4.2](../22-ux-spec.md):
- A run/interval picker.
- Severity-first grouping (Breaking → Deprecations → Additive → Docs).
- Per-API rollups.
- A real merge diff with version pickers.
- Accurate empty states ("History starts 2026-10-22 — no upstream changes since").
- Exports as a POST job plus a download.
- Tool-origin (format) changes hidden by default.

**Verify:** e2e on the fixture with one breaking change: visible in at most 2 clicks from Home, diff shows the removed field highlighted, digest download works.

### UX-5 [High] WCAG 2.2 AA failures across the app

**Evidence (axe, 48 scans = 24 routes/overlays × light/dark):**

| Rule | Impact | Nodes | Scans | Example |
|------|--------|------:|------:|---------|
| color-contrast | serious | 661 | 46 | Muted text `#777777` on `#ffffff` = 4.47:1; sidebar group labels `#747474` on `#f5f5f5` = 4.28:1 |
| label-content-name-mismatch | serious | 72 | 36 | Visible text differs from the accessible name |
| button-name | critical | 58 | 8 | Unnamed switches in the Sources table (`td:nth-child(6) .peer`) |
| target-size | serious | 20 | 6 | Graph zoom buttons |
| aria-required-attr | critical | 16 | 8 | Resize handles (`role=separator` without `aria-valuenow`) |
| scrollable-region-focusable | serious | 14 | 4 | Scrollable table wrappers |
| label | critical | 12 | 8 | Unlabeled inputs (Settings; FE-8) |
| aria-hidden-focus | serious | 10 | 2 | Focusable content inside `aria-hidden` |
| aria-required-children | critical | 8 | 8 | Tab/tree containers missing required children roles |
| aria-input-field-name | serious | 4 | 4 | CodeMirror `.cm-content` without a name |
| aria-valid-attr-value | critical | 4 | 4 | Radix trigger `aria-controls` to a missing id |
| aria-dialog-name | serious | 4 | 4 | Unnamed dialogs |
| empty-table-header, landmark-banner-is-top-level, page-has-heading-one, region | minor/moderate | 10 | — | — |

Keyboard and focus:
- A skip link exists and the tab order is logical on Overview.
- The focus ring on buttons and switches is a 2 px box-shadow at `rgba(6,150,215,0.35)`, which is low contrast on white and dark grey.
- At 200% zoom, Sources has controls 104 px outside the viewport. Other pages reflow.

**Fix:**
- Raise the weave `--foreground-muted` tokens to ≥ 4.5:1 in both themes (upstream). This one change removes most of the 661 failures.
- Name every icon button and switch (`aria-label` from the row context).
- Label inputs via `FormSection` (`htmlFor`/`id`).
- Use weave resizable panels with proper separator ARIA (`aria-valuenow`, min/max, keyboard arrows).
- Make scroll regions focusable, and name dialogs and the editor.
- Use an opaque focus-ring token with ≥ 3:1 contrast.
- Lay out the Sources table responsively at narrow widths.
- Add the axe gate in CI ([24 §6](../24-production-readiness.md#6-quality-gates-definition-of-done)).

**Verify:** 0 serious/critical axe violations on every route and overlay in both themes; a keyboard-only journey test for add-source, open-change and edit-note.

## Medium

### UX-6 [Medium] Visual hierarchy

- **Evidence:**
  - KPI tiles render the label bold and the value small and grey (Overview, Changes).
  - `PageFrame` blocks wrap tiles that are themselves cards, so borders sit inside borders.
  - The Vault toolbar is four unlabeled icons.
  - The Vault landing is an empty centre ("Select a note…") with an empty inspector, and no recent or changed notes.
  - The bottom status bar is an empty grey strip.
- **Fix:** the type and spacing rules in [22 §5](../22-ux-spec.md): value-first stat tiles, one surface level per region, labelled toolbars (icon + text or tooltip + `aria-label`), and useful empty states (recently changed notes, pinned notes).
- **Verify:** visual baselines reviewed; heuristic checklist in the PR.

### UX-7 [Medium] Error and feedback latency; stale state in Add from URL

- **Evidence:**
  - With simulated 500s, error UI appears after about 3.3 s on Overview, Changes, Sources, Vault, Jobs and Settings, because the query client retries before showing the error.
  - Add from URL accumulates toasts from earlier attempts ("Resolve failed … not-an-api_v9") across later valid inputs.
  - After resolving an `oauth_v2` subtree URL, the preview still showed "Autodesk Construction Cloud APIs · acc_v1 · subtree · ~397 pages" from an earlier input *(to verify: stale preview vs wrong resolution)*.
- **Fix:**
  - No retry for 5xx on user-initiated loads beyond one quick retry; show the error inline immediately with a "Retry" button.
  - Reset the resolve state on input change.
  - Replace toasts with inline validation inside the dialog.
- **Verify:** e2e — error UI in ≤ 1 s on a simulated 500; resolving two URLs in sequence shows only the second preview.

### UX-8 [Medium] Perceived performance

- **Evidence:**
  - `/api/system/health` takes 2.1–4.4 s per call and is polled on every page (PLAT-14).
  - `/api/ontology/meta-graph` takes 2.1 s.
  - The Graph page takes 13.5 s to settle (GRAPH).
  - Six Artifakt font files 404 on every load (FE-19).
  - The JS bundle loaded on every route is 909 KB gzip (FE-4).
- **Fix:** cached health, fonts shipped or the `@font-face` removed, bundle budgets, and skeletons only for loads over 300 ms.
- **Verify:** route LCP ≤ 1.5 s on the fixture; no failed requests on load.

## Low

| ID | Title | Fix |
|----|-------|-----|
| UX-9 | Cytoscape ignores 8-digit hex colours (`#80808080`, `#3c3c3cb3`), so edge and label colours fall back to defaults; "custom wheel sensitivity" warning | Convert tokens to `rgba()` for Cytoscape; use the default wheel sensitivity with a zoom-speed setting |
| UX-10 | "Discover sources 0/26" during a one-source sync; the job tray lists "Parse & render" and "Update graph" phases that never run | Phase list from the job's actual plan; totals from the filtered sources (PIPE-12) |

## Evidence that existing gates are blind

The repo's own Playwright suites (`routes.smoke`, `vault-crud`, `graph-explorer`, `baseline-screenshots`) **passed** against the sandbox, despite UX-1, UX-2 and UX-5. They drive dialogs by keyboard, ignore 404s and console errors, run no axe, and compare no screenshots (FE-9, OPS-11).

## Strengths to keep

- The connection-loss toast (clear copy, warning icon, notification badge) and automatic recovery.
- Live job progress in the tray and the tab title; cancel takes effect within about 6.5 s; the run is marked `cancelled`.
- Command palette (keyboard), Quick Open, job detail sheet, help drawer.
- Light and dark themes with density options; skip link; most pages reflow at 200% zoom.
