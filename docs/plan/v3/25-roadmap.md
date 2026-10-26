# 25 — Roadmap v3: milestones, exit criteria, traceability

Status: **proposed — awaiting owner review before any implementation** (AGENTS.md: plan → check in → implement).
Estimates are focused days for one developer, including tests. "Production ready" (decision D-1) is the **1.0 release at the end of M5**. M6–M9 add the differentiators and the agnostic adapters.

## 1. Milestones at a glance

| # | Milestone | Outcome | Est. | Depends on |
|---|-----------|---------|-----:|-----------|
| M0 | **Stop the bleeding** | Nothing can silently destroy data or be driven by a hostile web page | 5 | — |
| M1 | **Truth and gates** | CI runs and blocks; the app reports its real state; typed contract | 9 | M0 |
| M2 | **Repair data and vault** | Every note correct, adopted, indexed; identity and history trustworthy | 10 | M1 |
| M3 | **Agnostic core and workspace** | Source/Sink seams, no staging, workspace dirs, slim core, job queue | 8 | M2 |
| M4 | **UX v3** | New IA, first run, Home/Changes/Library/Sources/Activity, WCAG AA, budgets | 12 | M1 (contract); M2 for real data screens |
| M5 | **Release 1.0** | Install in minutes, Docker done right, ops, docs, security remainder | 6 | M3, M4 |
| M6 | **Alerts and tracking** | Notifications, watchlists, SDK/package and announcement tracking, probes | 8 | M5 |
| M7 | **Agents, search, relationships** | MCP server, `llms.txt`/skill, hybrid search, Explore reframe, optional AI | 10 | M3 (relations), M5 |
| M8 | **OpenAPI source and drift** | First non-TOC adapter; oasdiff-grade rules; docs-vs-spec drift report | 6 | M3 |
| M9 | **More sources and outputs** | Generic sites, Git Markdown, JSONL, Markdown-tree/static site, OpenAPI export, vault git history | 10 | M3, M8 |
| — | Team server (future) | OIDC, roles, Postgres implementation of `Database` | design only | M5 |

Total ≈ 84 days. The critical path to 1.0 is M0 → M1 → M2 → M3 → M5 ≈ 38 days, with M4 running in parallel once the M1 contract lands, so 1.0 ≈ 8–10 weeks for one developer.

```
M0 ─► M1 ─┬─► M2 ─► M3 ─┬─► M5 (1.0) ─┬─► M6
          │             │             └─► M7 ◄── (relations from M3)
          └─► M4 ───────┘                 M8 ─► M9   (after M3)
```

## 2. Milestone detail

Each milestone lists its work items (grouped, de-duplicated), the finding IDs it closes, and exit criteria. Exit criteria are automated checks in CI unless marked *(manual)*. The definition of done is in [24 §6.3](24-production-readiness.md#63-definition-of-done-applies-to-every-roadmap-item).

### M0 — Stop the bleeding (≈5 d)

| Work item | Closes |
|-----------|--------|
| Always-on request guard (Host, Origin/`Sec-Fetch-Site`, JSON content type) regardless of auth; refuse non-loopback bind without token; derive auth from actual bind; stop handing out the token to non-loopback/spoofed hosts | SEC-1, PLAT-1, PLAT-2, PLAT-3, SEC-6, OPS-1 (API part) |
| Dangerous settings restart-only and validated; job params and scopes validated (422); numeric constraints | SEC-2, PLAT-10 |
| Scoped sync can never archive outside scope (require sources; whole-source scope + complete discovery for archive; confirm large archives) | VAULT-2, VAULT-13 |
| Vault API write policy: `.md` only, deny dot-folders, canonicalise paths (ADS, trailing dot, reserved names), owner checks, trash keys confined | VAULT-9, VAULT-10, SEC-3 (enforcement part) |
| Editor integrity: `onChange` ref plus `key={filePath}`; protected ranges derived from markers; programmatic updates bypass the guard; LF normalisation on read and write | FE-1, FE-2, VAULT-4 |
| One bad YAML or encoding no longer fails sync or returns 500 (per-file isolation → conflict) | VAULT-6, VAULT-22 |
| Settings infinite render loop | FE-3 |
| Dialog z-index hotfix (app CSS) and upstream weave fix ticket | UX-1 |
| Test safety: central sandbox workspace fixture, no dotenv, routers via DI, remove global `TAS_DISABLE_PATH_CHECKS`; Playwright refuses `:8765` and starts its own seeded server | OPS-3, FE-9 (safety part), VAULT-25 |
| Guard: `reparse`/`migrate` refuse to run on a DB without a fresh backup and print a "use M2 repair" notice | PIPE-1 (containment) |
| Cypher hardening minimum: lexical deny list (`LOAD CSV`, `dbms`, `apoc` writes), transaction timeout, fail fast when down; compose Neo4j loopback-only with required password | GRAPH-4, SEC-7, GRAPH-3 (timeout part), SEC-11 |
| Security headers and CSP | SEC-8 |

**Exit:**
- Regression tests for each security item: a cross-origin form POST is rejected; a rebinding Host is rejected; a `0.0.0.0` bind without a token refuses to start.
- A scoped-sync golden test leaves other APIs byte-identical.
- An e2e test clicks into every dialog with the mouse.
- A tab-switch editor test writes to the right file.
- The test suite run with a poisoned `.env` and settings cannot touch paths outside its temp workspace.

### M1 — Truth and gates (≈9 d)

| Work item | Closes |
|-----------|--------|
| CI on all branches and PRs as required checks; pinned ruff config, lint fixed; Windows + Ubuntu, Python 3.11/3.13; cache, permissions, concurrency, artifacts | OPS-2, OPS-20 |
| Typed contract: response models everywhere, shared enums, RFC 9457 errors, cursor pagination, `/api/v1`, plugin routes in spec, `openapi-typescript` client, drift check, schemathesis | PLAT-7, FE-7, OPS-10, PLAT-20, PLAT-19 |
| Typed run/job outcomes (1:1), one cancel token, one progress writer, phases from plan | PLAT-8, PIPE-12, UX-10 |
| Structured logging (file + job logs mirror), tracebacks to file, no swallowed errors (ruff BLE001 enforced) | PLAT-9, GRAPH-2, OPS-16 |
| Scheduler: persisted `last_fired_at`, catch-up, enqueue when busy, timezone, fixed preview | PLAT-5 |
| Lease lock (atomic, heartbeat, host-aware) for all writer job kinds | PLAT-6 |
| Transactional migrations with automatic backup and version guard | PLAT-13 |
| Store: connection reuse, `synchronous=NORMAL`, batched logs; cached bounded health; `/healthz`, `/readyz` | PLAT-14, PLAT-18, GRAPH-12 (health part) |
| Graceful shutdown (cancel, drain, release) | PLAT-12 |
| SSE: snapshot not in ring, per-boot id prefix, delete legacy streams | PLAT-16 |
| Settings: one model with provenance; `.env` knobs honoured; `doctor --env`; secrets via keyring | PLAT-4, PLAT-22, PLAT-21 |
| Honest health and KPIs (typed outcomes + freshness) | UX-2, PIPE-10 (status part) |
| Hermetic tests (socket block, injected SDK/fetch transports); strict e2e (console, 4xx/5xx), axe gate, screenshot baselines; risk-based tests for auth, vault API, reparse, SSE, retention, watcher, CLI; coverage ratchet | OPS-4, OPS-11, OPS-12, FE-9, OPS-22 |
| Repo hygiene: untrack junk and the stale bundle, anchored ignores, CI hygiene check, `settings.example.yaml`, idempotent build | OPS-6, OPS-9, OPS-13, OPS-17 |

**Exit:**
- CI is green and required on Windows and Ubuntu.
- schemathesis passes and the generated client is unchanged.
- Health-state component tests pass.
- A cancelled run shows `cancelled` end to end.
- A killed-mid-run test leaves no stale lock after the lease expires.
- A restart does not reset the schedule (test with a fake clock).

### M2 — Repair data and vault (≈10 d)

| Work item | Closes |
|-----------|--------|
| Stable identity: `page_id` from `(source_id, url chain)`, order-independent disambiguator, merge stale rows | PIPE-3, GRAPH-1 (identity part) |
| Identity cut-over: diff from `page_versions`; 304/failure render from `documents`; stop writing `snapshots` | [21 §5.1](21-target-architecture.md#51-identity-cut-over), PIPE-5 |
| Fixed `reparse` (current pages only, version on normalized change, one tool summary per page, `finally`, dry-run) | PIPE-1 |
| Repair migration `tas-sync migrate v3`: backup → reparse → render → adopt dry-run → adopt → reindex → verify; baseline versions | PIPE-2, VAULT-1, VAULT-3 |
| Renderer fidelity: link rewriter, absolute CDN images, single H1, safe tags, unescaped titles, cell escaping | PIPE-6, VAULT-17 (format part) |
| Pinned folder titles; upstream renames become events with explicit move | PIPE-7 |
| Per-source failure isolation | PIPE-8 |
| Region merge safety (outside text, missing markers, BOM, string tags, `---` in values); stale tool keys and tags | VAULT-5, VAULT-15 |
| Index notes (MOCs) as tool notes with unique slugs; unique digest names with links | VAULT-7, VAULT-8 |
| Index maintained on every write; `vault reindex`; Obsidian-style link resolution; FTS search endpoint | VAULT-11, GRAPH-6 (links part), VAULT-26 |
| Vault performance: batched transactions, bulk link resolution, reverse link index for rename | VAULT-12, VAULT-20 |
| Lifecycle: archive/restore complete, conflict copies unique and resolvable, lost-update race (etag at apply), retention for trash/archive/conflicts | VAULT-14, VAULT-16, VAULT-21, VAULT-23 |
| Paths: shortening policy, filename sanitisation | VAULT-18, VAULT-24 |
| Compaction: drop `snapshots` after verification, retention, VACUUM, size report | PIPE-9 |
| Graph projection from v2 tables (interim, until M7 relations) | GRAPH-1 |

**Exit (real-data rehearsal on a copy, numbers recorded in the PR):**
- Notes with empty generated body ≤ 0.5%, each one explained.
- Manifest rows = tool notes; `note_index` rows = notes.
- 0 root-relative links, 0 relative images, 0 invalid tags, 0 duplicate H1; unresolved wikilinks ≤ 1%.
- Reparse run twice ⇒ 0 new ids and versions.
- DB ≤ 200 MB.
- Golden scenarios INV-1…INV-8 pass.
- A user region survives three syncs.
- A TOC title change ⇒ 0 moves.

### M3 — Agnostic core and workspace (≈8 d)

| Work item | Closes |
|-----------|--------|
| Workspace via `platformdirs`; package-data defaults; fail loudly on missing templates | PLAT-11, OPS-5 |
| `SourceAdapter` contract + registry; `aps_toc` adapter (re-resolve slugs from current TOC: INV-5); adapter-neutral resolver with fetch policy (SSRF allowlist, redirect re-check, private IP block) | [21 §6](21-target-architecture.md#6-sources-the-sourceadapter-contract), SEC-4 |
| `Sink` contract; `obsidian_vault` sink; remove staging/swap; real `run --plan` | [21 §7](21-target-architecture.md#7-outputs-the-sink-contract), VAULT-19, PIPE-13 |
| `Document`/`Operation` model; diff engine v3 (keyed, request/response rules, SDK members, status descriptions, whitespace normalisation, deprecation) | PIPE-4 |
| Relations table and extractors; vault "Relationships" section and properties | GRAPH-6, GRAPH-5 (vocabulary cleanup), GRAPH-15 |
| Slim core dependencies; real extras; lazy plugin imports; graph stats via plugin hook | OPS-15, GRAPH-10, PLAT-23 |
| DB-backed job queue with resource locks; CLI client mode and missing commands (`status`, `init`, `sources add`, `--json`) | PLAT-15, PLAT-17 |

**Exit:**
- Core installs and runs (sync, vault, UI) with no extras.
- Golden output is identical before and after the adapter and sink extraction (byte-for-byte).
- An SSRF test against a local listener is blocked.
- Diff rule table (PIPE-4) all green.
- Two queued jobs run in order without a 409.

### M4 — UX v3 (≈12 d, parallel with M2–M3 after M1)

| Work item | Closes |
|-----------|--------|
| IA (5 destinations, labelled top bar, one primary action), route redirects, feature-gated nav | UX-3, FE-16 |
| First-run wizard (UI + `init`) with catalogue and page counts | FE-22, UX-3 |
| Home (health line, since-last-visit, attention items) | UX-2, UX-6 |
| Changes redesign: cursor pagination, severity grouping, URL state, real merge diff with version pickers, digest export job + download, accurate empty states, format-only toggle | UX-4, FE-6, FE-14, FE-20 |
| Library: per-file editor, read-only generated region UI, landing state, virtualised tree with badges, CRUD via weave dialogs, rename and move, preview fidelity (aliases and headings), Open in Obsidian | FE-10, FE-11, FE-17, FE-26, UX-6 |
| Sources: catalogue, Add-from-URL inline validation, plan previews for destructive actions, rename badge | UX-7, VAULT-13 |
| Activity: unified runs and jobs, schedule, queue | PLAT-8 (UI part) |
| Accessibility: contrast tokens (upstream), names and labels, separator ARIA, focus ring, responsive tables | UX-5, FE-8 |
| Performance: vendor-only chunks, highlight.js core and plaintext default, bundle budget gate, fonts shipped or removed, skeleton timing | FE-4, FE-5, FE-19, UX-8 |
| Data layer: query-key factory, event-driven invalidation, cookie session plus 401 recovery, one SSE per browser (BroadcastChannel) | FE-12, FE-13, SEC-5 |
| Settings: schema-driven forms with inline errors, editor prefs applied, Neo4j test uses edited values | FE-15 |
| Shortcut registry and help sheet | FE-18 |
| Hygiene: ESLint and Prettier, knip dead code, weave primitives over duplicates (Resizable, AlertDialog, Pagination), i18n-ready strings and time formatting | FE-23, FE-24, FE-25, FE-27 |
| Upstream weave-shadcn 1.1.1: dialog stacking, muted contrast tokens, z-index scale | UX-1 (root), UX-5 (tokens) |

**Exit:**
- Journey e2e (mouse and keyboard variants) for: add API from URL → sync → open changed note → view diff → add my note → save.
- 0 serious/critical axe violations, both themes.
- Budgets met (entry ≤ 150 KB, route ≤ 400 KB gzip; LCP ≤ 1.5 s on the fixture).
- *(manual)* 5-task first-use test with two people new to the tool, each under 5 minutes unaided.

### M5 — Release 1.0 (≈6 d)

| Work item | Closes |
|-----------|--------|
| Wheel with built UI; `uv tool install` / `pipx`; `serve --open` with local-session launch URL; `schedule install` (OS task); `backup`/`restore` | OPS-5, OPS-6, IDEA-3 |
| Docker topology: one service, bind-mounted vault and workspace, loopback ports, required token, `/healthz`, Neo4j Community as an opt-in profile, `.dockerignore`, pinned digests, SBOM and trivy, multi-arch | OPS-1, OPS-7, OPS-8, OPS-14, GRAPH-11, SEC-11, OPS-23 |
| Security remainder: dependency upgrades (react-router, mermaid/katex removal, dev chain), token sent only to GitHub hosts, pip-audit and npm audit gates | SEC-9, SEC-10, SEC-12 |
| Release engineering: single version source, tags, Release Please changelog, GHCR, governance files (SECURITY, CONTRIBUTING, CODEOWNERS); licence and distribution terms confirmed with owners | OPS-18 |
| Docs IA: user guide, admin guide, generated config reference, API and MCP reference, architecture + ADRs, archive banners on v1/v2 docs | OPS-19 |
| DX: `justfile`, pre-commit, devcontainer, `.gitattributes eol=lf` | OPS-21 |

**Exit:**
- The package job installs the wheel in a clean venv on Windows and Linux and passes the serve smoke test.
- `docker compose up` on a clean machine: weekly sync + UI + vault visible on the host.
- A security gate with no high or critical findings.
- *(manual)* A new user goes from zero to first synced vault in ≤ 10 minutes following only the README.

### M6 — Alerts and tracking (≈8 d)

| Work item | Closes |
|-----------|--------|
| Notification hub: events (`changes.breaking`, `run.failed`, `source.stale`, `sdk.released`…), rules, in-app + webhook (Standard Webhooks signing) + Apprise (Teams Workflows, Slack, email); delivery log; test-send; Atom/JSON feeds | IDEA-1 |
| Watchlists (endpoints, APIs, scopes, packages) driving Home, notifications and digests | IDEA-13 (watchlist part) |
| `feed` adapter: APS blog RSS, per-API changelog parsing → `changelog_entry`; "announced vs silent" correlation badges | IDEA-9 |
| `packages` adapter: GitHub releases feeds, deps.dev (NuGet/npm/Maven), package → API mapping, SDK notes; replaces `sdk/tracker.py` | IDEA-6, PIPE-11 |
| Probe jobs for structural TOC changes and new APIs; staleness alarm | IDEA-11, PIPE-10 |
| Obsidian-native dashboards via Bases (`.base`), property type registry test | IDEA-10, VAULT-17 (dashboards part) |

**Exit:** fixture events deliver to a local webhook receiver with valid signatures; a breaking change on a watched endpoint produces exactly one notification; a TOC gaining a page triggers a scoped sync within one probe interval.

### M7 — Agents, search, relationships (≈10 d)

| Work item | Closes |
|-----------|--------|
| MCP server (stdio + `/mcp`), tools and resources per [23 §2](23-agents-and-ai.md#2-mcp-server), Settings → Agents | IDEA-2 |
| `llms` and `skill` sinks; `/llms.txt` | IDEA-4 |
| Hybrid search (FTS5 core, optional local embeddings), one search service for UI, palette and MCP | IDEA-7, GRAPH-8 |
| Explore reframe: scope matrix and calculator, resource map, ID provenance, change impact; incremental canvas; table alternative; Neo4j mirror from relations with typed properties; Cypher typed results | GRAPH-7, GRAPH-3, GRAPH-13, GRAPH-14, GRAPH-16, GRAPH-17, GRAPH-18, FE-21, UX-9 |
| Exports fixed with round-trip tests, as jobs + artifacts | GRAPH-9 |
| Optional LLM layer (off by default): provider interface, run summaries, breaking-change explainer, Q&A with citations, budgets, cache, audit | IDEA-14 |

**Exit:** the MCP tool-vs-REST parity tests pass; the scripted agent session answers three questions *(manual)*; hybrid search nDCG@10 ≥ FTS on the labelled set; with AI off, no LLM egress (socket test).

### M8 — OpenAPI source and drift (≈6 d)

| Work item | Closes |
|-----------|--------|
| `openapi` adapter (spec URL or git tree, e.g. `aps-sdk-openapi`), one `endpoint` document per operation, "spec available" badge | IDEA-8 |
| Severity rules aligned with oasdiff rule IDs and AIP-180; optional oasdiff binary integration | IDEA-8 |
| Docs-vs-spec drift report with issue-ready Markdown | IDEA-12 |

**Exit:** fixture spec versions produce oasdiff-equivalent breaking items; the drift report flags seeded mismatches with no false positives on the identical fixture.

### M9 — More sources and outputs (≈10 d)

| Work item | Closes |
|-----------|--------|
| `html_site` (sitemap/crawl, readability extraction, robots.txt, strict allowlist) and `git_markdown` adapters | IDEA-20 |
| `jsonl`, `markdown_tree` (Quartz/Starlight recipes) and docs-derived `openapi` sinks | IDEA-15, IDEA-17 |
| Optional vault git history (commit per run) | IDEA-16 |
| Docs health lint and feedback export | IDEA-18 |
| MCP Apps interactive diff (if client support is mature) | IDEA-19 |

**Exit:** each adapter and sink has golden tests and its own extra; a non-APS docs site syncs into a separate vault folder without touching `APS/`.

## 3. Traceability matrix (every finding → milestone)

| Area | M0 | M1 | M2 | M3 | M4 | M5 | M6 | M7 | M8–M9 |
|------|----|----|----|----|----|----|----|----|-------|
| SEC | 1, 2, 3, 6, 7, 8, 11 | — | — | 4 | 5 | 9, 10, 12 | — | — | — |
| PLAT | 1, 2, 3, 10 | 4, 5, 6, 7, 8, 9, 12, 13, 14, 16, 18, 19, 20, 21, 22 | — | 11, 15, 17, 23 | — | — | — | — | — |
| PIPE | 1 (containment) | 12 | 1, 2, 3, 5, 6, 7, 8, 9 | 4, 13 | — | — | 10, 11 | — | — |
| VAULT | 2, 4, 6, 9, 10, 13, 22, 25 | — | 1, 3, 5, 7, 8, 11, 12, 14, 15, 16, 17, 18, 20, 21, 23, 24, 26 | 19 | — | — | 17 (Bases) | — | — |
| FE | 1, 2, 3, 9 (safety) | 7, 9 | — | — | 4, 5, 6, 8, 10–27 (except 21) | — | — | 21 | — |
| UX | 1 (hotfix) | 2, 10 | — | — | 1 (upstream), 3, 4, 5, 6, 7, 8 | — | — | 9 | — |
| GRAPH | 3 (timeout), 4 | 2, 12 (health) | 1 | 5, 6, 10, 15 | — | 11 | — | 3, 7, 8, 9, 12, 13, 14, 16, 17, 18 | — |
| OPS | 1 (API), 3 | 2, 4, 6, 9, 10, 11, 12, 13, 16, 17, 20, 22 | — | 5, 15 | — | 1, 5, 7, 8, 14, 18, 19, 21, 23 | — | — | — |
| IDEA | — | — | — | — | — | 3, 5 | 1, 6, 9, 10, 11, 13 | 2, 4, 7, 14 | 8, 12, 15–20 |

IDEA-5 (supply-chain guardrails) is implemented across M1 (audit gates) and M5 (licence allowlist). Duplicated findings close together: SEC-1 = PLAT-3; PLAT-2 ≈ OPS-1 ≈ SEC-6; PLAT-7 = FE-7 = OPS-10; GRAPH-2 = OPS-16; PLAT-18 = OPS-8; SEC-7 ≈ GRAPH-4; SEC-5 ≈ FE-13; GRAPH-11 ≈ SEC-11.

## 4. Verification strategy

1. **Golden vault** scenarios for every invariant in [21 §9](21-target-architecture.md#9-invariants-each-becomes-a-named-test) (INV-1…INV-10).
2. **Real-data rehearsal** for M2, on a copy of the owner's DB and vault. A scan report (empty bodies, links, tags, manifest and index coverage, DB size) is attached to the PR and compared against the M2 exit numbers.
3. **Contract**: OpenAPI export + generated client unchanged + schemathesis.
4. **UI**: journey e2e (mouse and keyboard), axe, screenshot baselines, budgets.
5. **Live canary** (nightly): scoped sync of a small API against the CDN; drift opens an issue.
6. **Security regression suite**: CSRF/rebinding, SSRF, path policy, Cypher deny list, secrets never in responses.

## 5. Risks

| Risk | Mitigation |
|------|------------|
| Repair migration damages the owner's vault | Mandatory backup; dry-run report; rehearsal on a copy first; adoption is idempotent; conflicts copied, never overwritten |
| Upstream weave-shadcn fixes slip | App-side CSS hotfix for dialogs (M0) and token overrides for contrast; replace with upstream when released |
| APS changes TOC or HTML format | Golden corpus, nightly canary, `PARSER_VERSION` reparse path (now safe) |
| Scope creep from M6–M9 delays 1.0 | 1.0 is defined by M0–M5 only; M6+ ship as minor releases |
| AI features conflict with organisation policy | Off by default; providers chosen by config file; disclosures in Settings; no data beyond public docs without opt-in |
| Generic source adapters introduce SSRF | Fetch policy with allowlists is part of M3 and required for every adapter |
| Single developer bandwidth | Milestones are independently shippable; M4 parallelises with M2–M3 |

## 6. Open questions for the owner

| # | Question | Default if unanswered |
|---|----------|-----------------------|
| Q1 | May the M2 repair migration run on your real vault after a rehearsal on a copy? | Yes, after you review the dry-run report |
| Q2 | Vault folder names: keep current TOC-derived names ("Forma APIs" for `acc_v1`), or pin the names in `sources.yaml` ("Autodesk Construction Cloud APIs")? | Pin the current on-disk names; show upstream renames as suggestions |
| Q3 | Notification channels to support first: Teams (Workflows), email, or Slack? | Teams + in-app + webhook |
| Q4 | Distribution target for 1.0: internal package index, GitHub releases, or both? | GitHub releases (wheel + GHCR image) |
| Q5 | Keep the Neo4j mirror at all, given that relations land in the vault and SQLite? | Keep as an opt-in Community profile; revisit after M7 usage |
