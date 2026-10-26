# 10 — Second Opinion: Review & Critique

Date: 2026-10-14 · Branch reviewed: `feat/UI-updates` @ `e378b6a` (P0–P5 marked done in `docs/tasks/todo.md`)
Method: four parallel read/run audits (backend pipeline vs. real data, web API + UI at runtime with Playwright, weave-shadcn inventory, Alexandrie reference). Headline claims were re-verified by hand (file:line below). No tracked files were changed.

## 1. Verdict

The previous roadmap fixed real problems (job runner off the event loop, path safety, tokens), but it **optimised the periphery and never verified the product**. The product is the vault: one faithful Markdown note per APS page, kept current, with trustworthy change history. Today that is broken in ways all 25 green tests miss:

| # | Symptom (observed) | Root cause | Evidence |
|---|---|---|---|
| 1 | **~70 % of vault notes have an empty body** after any repeat run (all guides, changelogs, most SDK pages) | `model_snapshot()` excludes `prose_markdown`; the 304 and fetch-failure paths re-render from the snapshot | `parse/models.py:103-105`, `run.py:144-174`; e.g. `vault/APS/Forma APIs/Developer's Guide/BIM 360 Compatibility/BIM 360 Compatibility.md` has frontmatter + breadcrumb only |
| 2 | **`run --source X` deletes every other API's notes** | `merge_managed_vault` `rmtree`s each managed top-level folder | `vault/emit.py:63-73` (reproduced) |
| 3 | **Change history is erased every run**: 10 runs, 1 digest | `_Changes/` is a managed folder → rmtree | `vault/_Changes/` holds only `2026-10-07 Weekly Digest.md` |
| 4 | **Doc redeploys look like "all pages new"** | `page_key = sha(source_id:cdn_source)`, and `cdn_source` embeds a build slug that changes (tandem `-747281` → `-11564` this week) | `store/db.py:144` |
| 5 | **Removed pages are never reported**; notes just vanish | Diff only compares pages fetched this run | `diff/engine.py` |
| 6 | **Diffs miss most real changes**: removing a response field, retyping one, dropping a scope → 0 items | response bodies/scopes/samples/descriptions/auth never compared; any structured item suppresses the content fallback | `diff/engine.py:174-201,228` |
| 7 | **Glued text in 1,148+ notes**: `201Created`, `Must beBearer<token>`; `<token>` swallowed as HTML by Obsidian | `node.text(strip=True)` joins nodes without separators; cells not escaped | `parse/html_parser.py:40` |
| 8 | **SDK tracking produces nothing**, and an SDK network error **fails the whole run after all pages succeeded** (runs 9–10) | releases vs tags; npm 406 (GitHub Accept header reused); OpenAPI tree not recursive; no exception isolation | `sdk/tracker.py:53,60` |
| 9 | **Every dashboard route crashes** ("Page error", React #185) | `useJobLogTail` returns a new `[]` per `getSnapshot` → infinite render loop in `JobTray` (mounted in shell) | `web/src/jobs/useActiveJob.ts:18-19`; committed bundle hashes match source, crash shipped |
| 10 | **Neo4j works once, then "Driver closed"** (Graph 503, Cypher 500) | `with _driver(settings) as driver:` closes the cached singleton | `graph/neo4j_store.py:208,242,274,328,346,389,423` |
| 11 | Overview never shows "Healthy"; Changes type filter never matches | UI checks `status==="completed"` but runs store `"success"`; UI filters added/modified/removed but `change_type` stores category (`page`, `endpoint`…) | `OverviewPage.tsx:99-100` vs `run.py:397`; `ChangesPage.tsx:142` vs `run.py:184` |
| 12 | All error banners render empty | `StateBoundary`/`RouteErrorBoundary` pass `title/description` to weave `Banner`, which renders only children; hidden by `declare module "@adsk/weave-shadcn"` (everything typed `any`) | `components/StateBoundary.tsx:47`, `vite-env.d.ts:3` |

Also confirmed: SSE replays the whole buffer to every new connection (stale toasts on each load); invalid cron saved before validation (500, likely boot failure); schedule preview repeats one timestamp; four shipped source ids rejected by the API regex; `reparse` discards diffs and doesn't re-render; the concurrency lock is taken *after* staging is wiped (`run.py:219-226`); HTTP notes drop endpoint description, array-body note, auth context; prose headings become links (`[## Forma Apps](#forma-apps)`), duplicate H1, root-relative links and relative images broken in Obsidian; no wikilinks despite `cross_refs`.

## 2. What is good (keep)

- **CDN-based discovery** (TOC JSON + static page HTML) is the right call — the portal SPA 406s robots.
- **HTTP endpoint parsing is structurally sound**: method, URL, scopes, headers, URI params, nested body paths, response tables, verbatim samples (ACC assets-batch-create checked).
- **Raw HTML is content-addressed** (`data/raw/xx/<sha>.html`, 6,037 files) → every historical version is recoverable; a migration can rebuild clean history.
- Conditional GET, rate limiting, retries; job model + progress spec (02) is a sensible single-user design; local token / Host checks; vault paths are unique (6,291 notes, no collisions).

## 3. Why it went wrong (process critique)

1. **No end-to-end test of the product contract.** Nothing runs `sync → sync(304) → inspect vault`. Defects 1–3 are visible on the second run. Tests cover web/jobs/graph plumbing (most of the 25), only 3 touch parse/diff.
2. **No test renders a single route.** A one-line Playwright smoke would have caught the crash and empty banners.
3. **Type safety switched off at both seams**: the weave shim types the design system as `any`; the API has no generated client, so `completed`/`success` and `change_type` drift went unnoticed.
4. **Scope inversion.** ~1,360 LOC of ontology/Neo4j/RDF + ~1,600 LOC of jobs/web around a ~1,600 LOC core; half the nav and ~3.7 MB of bundle are graph tooling, while the user-facing value (notes, diffs, history) has no UI at all.
5. **Whole-folder replace as the vault policy** assumes every run is complete and the tool owns everything — incompatible with partial sync, history, and user editing.
6. **Snapshot ≠ version.** A snapshot row is inserted per fetch (every page has 2–3, no page has ever had 2 distinct versions), so "previous version" is meaningless and diffs have no stable base.
7. **"Done" was declared from plan checklists, not from observed behaviour** (contrary to AGENTS.md §4).

## 4. Critique of existing plan docs

- `01-bug-audit.md` — accurate for what it covered; **B-H5's fix (emit from snapshot) is itself defect #1.** B-M16 (semantic diff) deferred although it is core value. No findings on output fidelity.
- `02-job-progress-spec.md` — still valid; v2 keeps it with the SSE/replay corrections in [11](11-target-architecture.md) §9.
- `03-ui-ux-spec.md` — principles, state catalogue, a11y and responsive rules remain valid. IA is superseded: it centres Graph/Cypher and has no vault browser, editor, or diff viewer. v2 IA in [12](12-ui-ux-spec.md).
- `00-roadmap.md` open question #1 (weave as `file:` sibling, gitignored) was never resolved and still breaks clean clones.

## 5. Gaps vs. the requested functionality

| Capability | Today |
|---|---|
| URL-driven scraping sync | Only hand-known TOC ids (`acc_v1`); no portal-URL resolution; no subtree/page scope; no per-source "Sync now" in UI (and per-source sync is destructive) |
| Markdown file management | None — no API or UI to browse, view, edit, create, move notes |
| Diff comparisons | None — Changes page shows `{"message","severity"}`; no before/after; no stored Markdown to diff |
| Interval change summary | One digest file (others deleted); no "compare run A→B" |
