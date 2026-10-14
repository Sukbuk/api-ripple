# 14 — Overhaul Roadmap, Parity Matrix & Verification

Status: proposed — **awaiting review; no code changed.** Estimates = focused days, one developer, incl. tests.
Strategy: **in-place strangler refactor** on this repo (not a rewrite from scratch). The vault contract and golden tests come first, so every later phase is proven against the same output.

## 1. Phases

### R0 — Stop the bleeding (≈2–3 d) · *do first*
Hotfixes on the current code, each with a regression test:
- UI crash: stable empty array in `useJobLogTail` (`useActiveJob.ts:18`); `Banner` children not props (`StateBoundary.tsx:47`, `RouteErrorBoundary.tsx:25`).
- Contract mismatches: run status `success` vs `completed`; Changes filter on `change_type` categories.
- Neo4j: drop `with _driver(...)` (7 sites); `DriverError` → 503 in `/api/cypher`.
- Empty notes: include `prose_markdown` in stored model (stopgap for #1 until R1's document store).
- Disable destructive partial merge: `--source`/scoped sync merges only that source's subfolders, `_Changes` append-only (stopgap for #2/#3).
- SSE: snapshot-only for new connections; cron validate-before-persist + preview fix; source id regex.
- SDK stage isolated (warning, not failure).
- **Safety nets**: Playwright route smoke (every route, no console errors) + a first two-run golden test (`sync` then `sync` with all-304 against recorded fixtures) — both must fail on today's code and pass after.
**Exit:** dashboard loads every route; second run leaves notes non-empty; scoped sync leaves other APIs intact; smoke + 2-run golden green.

### R1 — Core data model & pipeline (≈8–10 d)
- Vault contract v2 doc + golden fixture corpus: ~25 recorded pages (HTTP, guide, SDK class/enum, GraphQL, changelog) + 2 TOCs via `httpx.MockTransport`/`respx`.
- `store/` repositories + migration runner; schema per [11 §4](11-target-architecture.md#4-identity--data-model); `page_id` identity.
- `documents` / `page_versions` (normalized hash), `pipeline/` stages + `SyncService`; `reparse` and `render` reuse stages; lock before work.
- Parser fixes: text joining, cell escaping, prose headings/H1, link/image rewriting, GraphQL vs SDK classification, HTTP extras (description, auth, data format, array body, sample labels, code fence languages). `PARSER_VERSION`/`RENDER_VERSION`.
- SDK tracker fixes ([11 §11](11-target-architecture.md#11-sdk-tracker-fixes)).
- `tas-sync migrate v2` ([11 §13](11-target-architecture.md#13-migration-from-the-current-dbvault-one-time-tas-sync-migrate-v2)).
**Exit:** golden scenarios pass — 200→304 idempotent (byte-identical vault), CDN slug change ⇒ 0 changes, fetch failure ⇒ note unchanged, reparse ≡ sync output; migration on a copy of the real `data/state.db` yields non-empty notes for all 6,291 pages.

### R2 — Vault writer, protected regions, history (≈5 d)
- `VaultPlan/Apply` with manifest; atomic per-file writes; archive removed pages; moves on breadcrumb change; append-only `_Changes/`.
- Protected regions + user frontmatter preservation + drift → conflicts; file watcher + note index/FTS/links.
**Exit:** scenarios: user region survives 3 syncs; user file inside `APS/` untouched; Obsidian-style edit of generated region produces conflict file + row; removed page archived only when discovery complete; plan preview matches apply.

### R3 — Diff engine v2 & changes API (≈4–5 d)
- Semantic keyed diff + severity; text diff; prose section diff; page events (added/removed/moved/renamed); `origin` tagging.
- Endpoints: versions, diff, changes (filters/pagination), summary, digest export; runs typed.
**Exit:** table-driven tests for every category (incl. the audit's "remove response field / retype / drop scope ⇒ 3 items, correct severity"); interval summary equals sum of per-run digests.

### R4 — Sources & URL targets (≈3–4 d)
- `TargetResolver` (portal URL, CDN URL, TOC id; ids with `-`/`.`), source scopes (subtree include/exclude, pages), scoped sync/schedule; sources API v2.
**Exit:** resolver tests for page / subtree / root / unknown / portal-only URLs on recorded TOCs; scoped sync touches only its scope (golden).

### R5 — weave-shadcn 1.1.0 (≈4–5 d, parallel with R1–R4)
Items in [13 §2](13-weave-shadcn-upstream.md#2-upstream-work-items-release-110); vendored tarball in `web/vendor/`.
**Exit:** `dist/index.d.ts` present; consumer fixture typechecks; Storybook stories for new components; tas-sync builds from a clean clone.

### R6 — Frontend foundation v2 (≈5–6 d)
- Generated OpenAPI client; remove `any` shim; zustand stores; lazy route chunks; new IA shell; carry over Job Tray/toasts/palette/help/onboarding.
- Adapters: `FileTree` (spike: react-arborist vs headless-tree, 1 d), `MarkdownEditor`, `MarkdownPreview`, `DiffView`.
**Exit:** typecheck with real weave types; adapters' component tests; main chunk ≤ 400 KB gzip; route smoke green.

### R7 — Feature UI (≈8–10 d)
In value order: Changes timeline + diff viewer → Vault workspace (tree, tabs, preview/edit/split, inspector, conflicts, search, quick-open) → Sources + Add-from-URL + scope editor → Overview v2 → Settings tabs (Features, Vault, Editor) → Activity plan preview.
**Exit:** [12 §9](12-ui-ux-spec.md#9-quality-gates-new--the-gaps-that-let-p0p5-ship-broken) gates; visual + axe protocol; first-run test: user adds an API from a URL, syncs it, opens a changed note and its diff unaided in < 5 min.

### R8 — Explore module (≈4 d)
- Move ontology/projection/exports/neo4j to `plugins/graph` with extras; feature flags; projection on `page_id`; lazy Explore chunk; Links view on `note_links`.
**Exit:** core installs and runs with `features.graph=false` and no graph deps; with graph on, Graph/Cypher/Ontology/exports pass existing API tests; Neo4j survives repeated calls.

### R9 — Packaging, CI, Docker, docs (≈3 d)
- Stop committing `web/static` bundle → Docker multi-stage (Node build → Python image); `tas-sync serve` friendly message if bundle absent; untrack `egg-info`.
- CI: pytest (unit + golden), ruff, `npm run typecheck/test/build`, OpenAPI drift check, Playwright smoke, Docker build.
- Update `SPEC.md`, `README.md`, mark `00–03` superseded where applicable; retention job (raw/job logs).
**Exit:** `docker compose up` on a clean machine: weekly sync + dashboard + vault UI work; CI green.

Total ≈ 47–56 days; **R0 alone restores a usable product in < 1 week**; R1–R3 deliver trustworthy content and diffs before any new UI is built on them.

```
R0 ─► R1 ─► R2 ─► R3 ─► R4 ─────────────┐
       └── R5 (parallel) ─► R6 ─► R7 ───┴─► R8 ─► R9
```

## 2. Feature parity matrix

| Existing feature | v2 | Phase |
|---|---|---|
| CLI `doctor`, `discover`, `run [--source]`, `reparse`, `serve` | Kept; `run` gains `--scope/--plan`; `render`, `migrate v2` added | R1/R4 |
| CLI `graph rebuild/push-neo4j/export` | Kept under graph plugin | R8 |
| Vault notes, MOCs, dashboards, Run Log, digests, JSON reports | Kept (contract v2; digests now retained) | R1/R2 |
| Conditional GET, rate limit, retries, success threshold | Kept (+ Retry-After; threshold gates destructive actions) | R1 |
| Semantic change detection | Extended (all fields, severity, removed/moved) | R3 |
| SDK tracking | Fixed (tags/npm/recursive tree) | R1 |
| Weekly cron (Docker supercronic) + in-app scheduler | Kept (+ scoped schedules) | R4/R9 |
| Job queue, progress, cancel, SSE, Job Tray, toasts | Kept (spec 02 + §9 corrections) | R0/R6 |
| Overview, Jobs, Schedule, Settings, Sources | Kept/upgraded | R7 |
| Changes page | Rebuilt with diff viewer | R7 |
| Search (entities + pages) | Vault search + entity search in Graph | R7/R8 |
| Graph explorer (NVL), Cypher console, Ontology, exports, Neo4j test | Kept in Explore (optional) | R8 |
| Command palette, help drawer, onboarding, themes, ui-prefs | Kept | R6 |
| API token / Host-Origin guard, path ownership | Kept (+ vault path-safety for file API) | R2 |
| **New**: vault browser/editor, protected regions, version history, diff viewer, URL targets, interval summaries, conflicts, link graph | — | R2–R7 |

## 3. Verification strategy ("would a staff engineer approve?")
1. **Golden vault tests** (pytest): recorded TOC/HTML fixtures → full pipeline → compare vault tree to `tests/golden/vault/`; scenarios listed in each phase exit. Golden updates require a reviewed diff (`pytest --update-golden` writes, reviewer inspects).
2. **Old-vs-new diff on real data**: run current `feat/plans` pipeline and v2 on the same `data/raw` corpus (no network); produce a report of path-set differences and per-note content diffs; every difference must map to a §3 "Changed" row in [11](11-target-architecture.md#3-vault-contract-v2).
3. **API contract**: OpenAPI snapshot test; generated TS types committed and checked.
4. **UI**: route smoke + component tests + visual/axe protocol; manual Obsidian check (open vault, reading view hides markers, wikilinks resolve, tags valid).
5. **Live canary**: one scheduled scoped sync (`applications_v1`, 14 pages) against the real CDN in CI nightly — catches upstream HTML/TOC format drift.

## 4. Decisions (D1–D2 confirmed; D3–D6 defaults stand unless changed)
| ID | Question | Default |
|---|---|---|
| D1 | Removed pages: archive to `_Archive/` or delete? | ✅ **Confirmed 2026-10-14: Archive** (keeps backlinks; reversible) |
| D2 | Images: absolute CDN links or download into `_Assets/`? | ✅ **Confirmed 2026-10-14: CDN links** by default; download into `_Assets/` as opt-in setting |
| D3 | Ship Artifakt fonts in weave dist? | Needs brand/licence confirmation; fallback system stack |
| D4 | Optional git commit of the vault per run (history in Obsidian Git)? | Out of scope; revisit after R3 (versions already in SQLite) |
| D5 | Raw HTML retention | Keep all versions' raw; prune non-version raw after 30 d |
| D6 | Generic (non-APS) sites | Out of scope (confirmed: APS any granularity) |

## 5. Risks
| Risk | Mitigation |
|---|---|
| Upstream HTML/TOC format changes break parser silently | Golden corpus + nightly canary + `PARSER_VERSION` reparse path |
| Migration mis-merges pages across slug changes | Dry-run report before apply; backups; collision log |
| Protected-region markers confuse Obsidian users/plugins | HTML comments (hidden in reading view); documented; user region below marker only |
| Users edit generated text in Obsidian | Drift detection → conflict file, never data loss |
| weave 1.1.0 slips | Adapters wrap Radix/`react-resizable-panels` directly with same API; swap later |
| Scope creep (rendered diff, git history, generic sites) | Marked stretch/out-of-scope above |
