# 36: Roadmap v4: milestones, exit criteria, traceability

Status: **docs approved by the owner 2026-10-26; implementation not started.** Each milestone still checks in before it starts (AGENTS.md).

Estimates are focused days for one developer, including tests. Exit criteria are CI checks unless marked *(manual)*. The v3 definition of done applies ([v3/24 §6.3](../v3/24-production-readiness.md)): **a box is ticked only with a link to the CI run where its check passed.**

## 1. Milestones

| # | Milestone | Outcome | Est. | Depends on |
|---|-----------|---------|-----:|------------|
| A0 | **Finish the foundations v3 claimed** | One identity path, real typed contract, mandatory SSRF, golden tests in CI | 6 | — |
| A1 | **Brand, rename and theme** | Package and every identifier renamed to `apiripple` with shims; APIRipple everywhere visible; weave brand layer, ADSK Black and ADSK Light | 7 | — (rename commit lands **before** A0 starts; the rest runs in parallel with A0) |
| A2 | **Registry** | Domains, sources and targets in SQLite; APS imported as a domain; YAML import and export; per-source hosts | 6 | A0 |
| A3 | **Connector core and per-source runs** | Full adapter contract; `aps_toc` behind it with byte-identical output; per-source lock, publish and schedule; one scheduler owner | 10 | A2 |
| A4 | **APIRipple UX** | Shell and screens from [34](34-ux-spec.md); weave 1.2.0 components; wizard | 12 | A1, A2 (API); A3 for runs and schedule |
| A5 | **New sources** | `openapi` (with optional oasdiff), `url_list`, `feed`; docs-vs-spec drift | 8 | A3 |
| A6 | **Change intelligence** | Risk, evidence, watchlists, inbox, insights, scoped notifications, metrics fixture | 7 | A3; A5 for OpenAPI risk |
| A7 | **Agent surface** | MCP server (read-only), `llms.txt` sink | 5 | A3 (Document model), A6 fields |
| A8 | **Pilot and 0.x release** | Install in 10 minutes, docs, 3–5 user pilot, go/no-go | 4 + pilot | A4, A6 |
| — | Deferred | Source and insight packs (ZIP), sitemap, git_markdown, GraphQL, Scalar viewer, AI summaries, team server | — | Pilot evidence |

The total is about 65 days. The critical path is A0 → A2 → A3 → A6 → A8 (about 33 days). A1 runs alongside A0, A4 alongside A3 and A5, and A7 alongside A6.

```text
A0 ─► A2 ─► A3 ─┬─► A5 ─► A6 ─┬─► A8
A1 (rename first) ┼─► A4 ─────┘
                └─► A7 ◄── (A6 fields)
```

## 2. Milestone detail

### A0: Finish the foundations v3 claimed (≈6 d)

| Work item | Closes |
|-----------|--------|
| Retire `snapshots` reads and writes: `pipeline/page.py:98,130,184`, `reparse.py:136`, `ontology/project.py:484`, `pipeline/document_base.py` fallback | v3 M2 (open), CP-2 |
| Fetch policy is mandatory. `FetchClient` can't be built without a policy; `refresh_toc_page` and the 404 retry route through it. | v3 SEC (SSRF opt-in) |
| Stop serving the token from `GET /api/system/session`; use a same-origin session cookie; keep auth on for loopback | LF-05, v3 SEC |
| Golden end-to-end tests run in CI (they are currently excluded) | v3 M1 |
| Real response models on the routers A2 and A4 touch; `openapi-typescript` generates `web/src/api/generated/`; drift check fails on a diff | v3 M1 (overstated) |
| Correct `docs/tasks/todo.md`: un-tick the v3 items the code doesn't support, with a note | lesson 2026-10-22 |

**Exit:**
- `rg latest_snapshot source/` returns nothing.
- A test proves a `FetchClient` without a policy raises.
- Golden two-run vault test is green in CI.
- The generated client differs from committed code in 0 lines.

### A1: Brand, rename and theme (≈7 d)

| Work item | Closes |
|-----------|--------|
| **First commit, alone:** `source/tas_sync` → `source/apiripple`; rewrite imports and string references; `tas_sync` shim with `DeprecationWarning`; rename `.sln`/`.pyproj`; logger name | BR-15 (D-4) |
| `brand.py` and `brand.ts`; all display strings routed through them | BR-2 |
| `apiripple` distribution and CLI, `tas-sync` alias with a deprecation notice | BR-3 |
| `APIRIPPLE_*` env with `TAS_*` fallback; `X-APIRipple-Token` plus the legacy header; `x-apiripple-*` schema extensions | BR-4, BR-5, BR-6 |
| Dual-read region markers and owned marker; storage-key migration; RDF namespace bump; user agent | BR-7, BR-8, BR-10, BR-11, BR-14 |
| `apiripple workspace migrate` (dry run → backup → move → verify) | BR-9 |
| Brand assets into `web/public/brand/` (+ light and monochrome variants, favicon set, manifest); TopNav logo | BR-1, CP-13 |
| weave W1 brand dimension, W2 ADSK Black and ADSK Light, W3 tokens; theme follows the OS (ADSK Light or ADSK Black) by default | W1–W3 |
| CI brand-lint allowlist script | BR-2 Verify |

**Exit:**
- The rename commit passes the full suite unchanged (pytest, golden, web build, e2e). `import tas_sync` works and warns. `rg tas_sync source/` finds only the shim.
- Brand-lint is green.
- Old-version vault plus a new sync gives 0 changed bytes in unchanged notes.
- Workspace migration rehearsal numbers are in the PR.
- Contrast test passes for every brand × scheme pair.
- *(manual)* Screenshot review of the shell in 3 schemes.

### A2: Registry (≈6 d)

| Work item | Closes |
|-----------|--------|
| Migration `007_registry.sql`; `RegistryRepo` carved out of `Store`; directory-scanned migrations with checksums | ARC-1, [32](32-target-architecture.md) §4 |
| Idempotent APS import from `sources.yaml` into domain `aps` | Copilot F7, acceptance 1 |
| `/api/v1` routers for domains, sources, targets and adapters (typed) | [32](32-target-architecture.md) §7 |
| Per-source `allowed_hosts` with explicit consent; private ranges always denied | [32](32-target-architecture.md) §8 |
| `apiripple config export` and `import --dry-run` (YAML `schema_version: 1`, no secrets, no prune by default) | Copilot SCHEDULING §import |
| `apiripple migrate v4` (dry run, backup, verify) and a rehearsal on a copy of real data | [32](32-target-architecture.md) §9 |

**Exit:**
- 26 enabled APS sources imported, plus the disabled ones.
- 0 `page_id` changes and 0 note-path changes (manifest compare).
- Re-running the import creates 0 rows.
- An import file can't add `127.0.0.1` or `10.0.0.0/8` hosts.
- Contract tests cover 409 and 422 codes.

### A3: Connector core and per-source runs (≈10 d)

| Work item | Closes |
|-----------|--------|
| Full `SourceAdapter` contract; `Document` becomes the stored model; APS diff rules move into a rule set | ARC, CP-1, v3 M3 (scaffolding) |
| `aps_toc` behind the contract; SDK tracking becomes an opt-in APS hook | Copilot P2-02, P2-09 |
| Per-source lock, config snapshot, stages; `SOURCE_BUSY` | [32](32-target-architecture.md) §5 |
| Per-source sink plan and apply; **remove `.tas-sync-staging` and `atomic_swap_staging`**; `Sink` protocol without APS terms | v3 "no staging", CP-6 |
| Missing-document confirmation (2 healthy discoveries) | ARC-INV-5 |
| Schedules per source and domain with inheritance; APScheduler rebuilt from SQLite; remove supercronic; repurpose `schedule_install` | D-8, CP-12, BR-12, BR-13 |

**Exit:**
- APS golden output is **byte-identical** to before A3.
- An injected publish failure in source A leaves source B's files hash-identical.
- A below-threshold run leaves the subtree byte-identical.
- A failed discovery followed by a missing page reports no removal.
- Restarting gives identical effective schedules with no duplicate jobs.
- `docker compose up` shows a single scheduler in the logs.

### A4: APIRipple UX (≈12 d)

| Work item | Closes |
|-----------|--------|
| weave 1.2.0: W4–W8, Storybook with axe, vendored tarball | [35](35-weave-shadcn-plan.md) |
| Shell: rail with collapsible groups and badges, context panel (`MasterList`), breadcrumbs, scoped Ctrl K, new routes plus redirects | [34](34-ux-spec.md) §3, M-1 to M-3 |
| Overview, Domain overview, Source overview and settings, Documents, Runs | UX4-1, UX4-3 to UX4-5, UX4-8, UX4-9 |
| Add domain, add source wizard (validate and preview, explicit host consent, created disabled), first run | UX4-6, UX4-7, UX4-10 |
| App-side duplicates removed (DiffView, filter rows, Resizable) | W6 |

**Exit:**
- e2e journeys pass with mouse **and** keyboard:
  - add a domain, then add an OpenAPI source from a fixture, validate, enable and sync;
  - switch domain and check counts, changes and search scope;
  - deep-link refresh on the source Graph and Runs tabs.
- 0 serious axe issues.
- Bundle budget green.
- *(manual)* 5-task hallway test.

### A5: New sources (≈8 d)

| Work item | Closes |
|-----------|--------|
| `openapi` adapter (3.0/3.1, operations as Documents, local `$ref` with caps); native diff rules | v3 M8, Copilot P2-08 |
| Optional oasdiff adapter (pinned, local, sandboxed, version-checked JSON); proof of concept on 10–20 fixture pairs | [33](33-change-intelligence.md) §3 |
| `url_list` adapter (explicit pages, text detector, JS-rendered warning) | Copilot P2-07 |
| `feed` adapter (register `feed_rss.py`; GitHub releases) | v3 M6 leftover |
| Docs-vs-spec drift report (domain level) | v3 M8 |

**Exit:**
- A YAML key reorder produces 0 changes.
- An added required parameter produces exactly one `potential_breaking` (native) or a mapped oasdiff rule.
- Without oasdiff, the UI shows "Contract analysis unavailable", never "no changes".
- The `url_list` fixture produces no `breaking`.
- Syncing a non-APS domain makes 0 requests to Autodesk or GitHub hosts.

### A6: Change intelligence (≈7 d)

| Work item | Closes |
|-----------|--------|
| Migration `008_change_intel.sql`; legacy backfill; APS rule mapping to risk | [33](33-change-intelligence.md) §2, §4 |
| Watchlists (migrate `watchlist_items`), unread badges, rules linked to watchlists | [33](33-change-intelligence.md) §5 |
| Inbox UI: grouping, filters, detail drawer with evidence, keyboard review, mute with expiry | UX4-2, [33](33-change-intelligence.md) §6 |
| Insight notes and Prepare brief | [33](33-change-intelligence.md) §7, CP-7 |
| Teams card formatter; watchlist-scoped notifications | [33](33-change-intelligence.md) §8 |
| 30-event labelled fixture set and metrics job | [33](33-change-intelligence.md) §10 |

**Exit:**
- 0 unsupported `breaking` labels in fixtures.
- A rescan creates 0 duplicate rows.
- Deleting a watchlist leaves change and insight counts unchanged.
- A sync after editing an insight's interpretation leaves that section byte-identical.
- The metrics job prints precision and recall and fails below baseline.

### A7: Agent surface (≈5 d)

| Work item | Closes |
|-----------|--------|
| MCP server (stdio plus streamable HTTP at `/mcp`), read-only, the same query services as REST | v3 M7, D-10 |
| Tools: `search_docs`, `get_document`, `get_endpoint`, `list_domains`, `list_sources`, `list_changes` (with risk and evidence), `diff_document`, `find_by_scope`, `resolve_url` | v3/23 §2 |
| `llms.txt`, `llms-full.txt` and `llms-changes.txt` as a derived sink per domain | v3/23 |

**Exit:**
- MCP results equal REST results on the same fixtures (parity test).
- A scripted agent session answers "what changed in the OAuth scopes this month" with citations.
- With AI off, 0 outbound LLM sockets.

### A8: Pilot and 0.x release (≈4 d plus the pilot window)

| Work item | Closes |
|-----------|--------|
| Wheel install on Windows and Linux; `apiripple init`, `serve --open`, `doctor`; docs IA (getting started, concepts, adapters, troubleshooting) | v3 M5 leftovers |
| Release notes, data locations, backup and restore, migration and rollback, known limits | Copilot MIGRATION, LF-07 |
| Pilot with 3–5 users, tasks T1–T7, baseline comparison, consented notes in `docs/pilot/` | Copilot PRODUCT_VALIDATION |

**Exit:**
- From a clean machine to the first synced source in ≤ 10 minutes *(manual, recorded)*.
- At least 4 of 5 pilot users complete T1–T3 and T5.
- Decision recorded: **proceed**, **iterate on the review UX**, or **pause adapters**.

## 3. Traceability

### 3.1 v3 milestones

| v3 | v4 home |
|----|---------|
| M0 | Done; regressions guarded by existing tests |
| M1 (typed contract, golden in CI) | A0 |
| M2 (identity cut-over) | A0 |
| M3 (seams, staging, slim core) | A3; slim core continues alongside |
| M4 (UX v3) | Superseded by A4 |
| M5 (1.0) | A8 (0.x pilot first; 1.0 after the pilot) |
| M6 (alerts, watchlists, feeds) | A5 (feed), A6 |
| M7 (MCP, search, AI) | A7; AI stays deferred |
| M8 (OpenAPI, drift) | A5 |
| M9 (more sources and outputs) | Deferred except `url_list` and `llms` |

### 3.2 Copilot tasks

| Copilot | v4 home |
|---------|---------|
| P0 | A0 |
| P1 | A2 |
| P2 | A3, A5 |
| P3 | A3 |
| P4 | A3 (scoped graph), A2/A4 (scoped queries) |
| P5 | A4 |
| P6 | A1, A8 |
| P7 | Deferred |
| D0 | A0, A5 (oasdiff proof of concept), A6 (fixtures) |
| D1 | A2–A4 |
| D2 | A6 |
| D3-01 to D3-02 | A6 (insights) |
| D3-03 to D3-06 | Deferred (packs) |
| D3-07 | A6 (brief) |
| D4 | A8 |
| D5 | Deferred |

## 4. Open questions for the owner

| # | Question | Recommended default |
|---|----------|---------------------|
| Q6 | Keep the `tas_sync` import path until the name is final (D-4)? | **Answered 2026-10-26: rename everything now**, with shims (A1) |
| Q7 | APIRipple default appearance? | **Answered 2026-10-26:** follow the OS, using ADSK Black in dark mode and ADSK Light in light mode |
| Q8 | Does weave-shadcn 1.2.0 (brand layer, components) go upstream to `Sukbuk/weave-shadcn` for other consumers? | Yes, as an additive minor release |
| Q9 | Charts: wrap `recharts` in a `/charts` subpath, or drop it and keep SVG sparklines only? | Sparklines only for A4; add charts if the Overview needs trends after the pilot |
| Q10 | Is oasdiff (Apache-2.0 Go binary) acceptable as an optional local dependency? | Yes, optional and detected, never bundled until reviewed |
| Q11 | Do insight notes live in the domain's vault folder (`<Domain>/_Insights/`) or a global `_Insights/`? | In the domain folder |
| Q1–Q5 (v3) | Still on roadmap defaults | Unchanged |
