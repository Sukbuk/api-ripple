# 30: Review of the Copilot APIRipple plan pack

Date: 2026-10-26 · Commit `03a2339` · Status: **proposed**

Inputs: `.copilot/plans/*.md` (15 plan docs and 2 task lists, about 2,700 lines), `.copilot/plans/APIRipple Authentication Dashboard.png`, `.copilot/img/apiripple-dark.*`. Each claim was checked against the code at `03a2339`.

## 1. Verdict

The pack is **strong on product thinking and safety, but weak on grounding**.

- **Strengths.** It frames the product well: evidence over volume, no false "breaking" claims, source isolation, and local-first as a set of tests you can run. Its domain → source → target model, schedule inheritance and build-versus-integrate method (oasdiff) are right.
- **Weaknesses.** It was written against an old snapshot of the repo. Its own review says it analyzed an "uploaded `tas-sync-feat-plans.zip`" and found "three tests". The pack ignores most of the v3 work that has since landed. It links to six documents that don't exist. It runs three task numbering schemes alongside v3's, and it designs more machinery than a single-user local tool needs.

**Recommendation:** absorb its product contract and safety invariants, rebase its architecture on the code that exists, cut about a third of its scope, and retire the pack once v4 is approved.

## 2. What the pack gets right (keep)

| # | Strength | Where it lands in v4 |
|---|----------|----------------------|
| 1 | **Success means a shorter time from a provider change to a well-supported action, not the number of pages fetched.** | [31](31-product-and-brand.md) §1 |
| 2 | **Risk semantics separated from operation.** `add`/`remove`/`change` is an operation. `breaking_contract` is allowed only from a structured rule with evidence. Generic HTML changes can never claim breaking. | [33](33-change-intelligence.md) §2 |
| 3 | **Missing-document policy:** a document counts as removed only after **two consecutive healthy, complete discoveries**. A failed or partial run is never evidence of deletion. | [32](32-target-architecture.md) §5, INV-11 |
| 4 | **Source isolation:** one source's run can never touch another source's notes, graph rows or success ratio. | [32](32-target-architecture.md) §5 |
| 5 | **Local-first contract LF-01…LF-12.** Each item has a test (no account, offline reading, no CDN, no telemetry, loopback default). | [32](32-target-architecture.md) §8 |
| 6 | **Schedule and policy inheritance** (global → domain → source), with the **origin of every effective value shown** in the UI. | [32](32-target-architecture.md) §6, [34](34-ux-spec.md) |
| 7 | **Build versus integrate:** oasdiff as an optional, pinned, sandboxed local subprocess, with a native fallback labelled `risk=unknown`. changedetection.io as a benchmark only. | [33](33-change-intelligence.md) §3 |
| 8 | **Wizard rule:** validate and preview before enabling; never fetch because the user typed or saved something. | [34](34-ux-spec.md) UX4-6 |
| 9 | **Pilot protocol with stop criteria:** 3–5 users, tasks T1–T7, a labelled fixture set for precision and recall, "pause connectors if the review flow doesn't help". | [36](36-roadmap.md) A8 |
| 10 | **Honest labelling:** every doc says "proposed, not implemented". | v4 convention |

## 3. Findings

Severity follows the v3 rules. Each entry gives the evidence, then the fix.

### CP-1 [High] The baseline is stale, so the architecture tables describe code that no longer exists

| Copilot claim | Code at `03a2339` |
|---------------|-------------------|
| "Current graph supports Sigma.js/Graphology" (`DASHBOARD_UX`) | Cytoscape and fcose (`web/package.json:27-28`) |
| "`App.tsx` has four unscoped tabs" | React Router with 13 routes, lazy pages and a weave app shell (`web/src/App.tsx`, `layout/AppShell.tsx`) |
| "scheduler `_state` is memory-only; `/api/schedule`" | Schedule persisted in `app_state` (`web/scheduler.py:20-56`), jobs table, SSE v2 |
| "Create `schema_migrations` table and numbered migrations" | Already exist: `store/migrations/002–006`, `migrate_runner.py` |
| "Introduce a connector protocol" in new `connectors/` and `pipeline/` packages | `adapters/` (`base.py`, `aps_toc.py`, `registry.py`), `sinks/`, `pipeline/` and `core/document.py` already exist, but are thin |
| "Three tests exist in `tests/test_portal_and_parse.py`" | About 35 test files, about 112 tests, golden corpus, schemathesis, Playwright, and CI on Windows and Ubuntu |

**Impact:** implemented as written, the pack would create a second set of abstractions next to the existing ones (`connectors/` next to `adapters/`, a new migration engine next to `migrate_runner`). That doubles the seams v3 is already struggling to finish.

**Fix:** v4 [32](32-target-architecture.md) extends the existing `adapters/`, `sinks/`, `core/` and `store/migrations` packages. No parallel packages.

### CP-2 [High] The data model is built on the identity that v3 is retiring

The pack adds `domain_id` and `source_uuid` columns to `pages`, `snapshots`, `changes`, `runs`, `entities` and `edges`, keyed on the legacy `page_key`. v3 moved identity to `page_id` with `page_versions` and `documents` (migration 002), and plans to retire `snapshots`. That retirement is only partly done: `pipeline/page.py:98,130,184` and `ontology/project.py:484` still read snapshots.

**Fix:** finish the v3 cut-over first (A0). Then add scope through `page_registry` and `page_versions` (one join), not to six tables. See [32](32-target-architecture.md) §4.

### CP-3 [High] The UUID source identity forces a rewrite of every existing page ID

The pack proposes UUID source IDs plus `legacy_source_id`, `legacy_vault_prefix` and dual keys, which reflect its "slugs are mutable" premise. Today `page_id = "{source_id}:{url_path_chain}"` (`identity/page_id.py:19`), and notes link by that identity.

**Fix:** make source IDs **immutable slugs, unique across the workspace** (D-6), with an editable display name. This gives the same stability as UUIDs with zero data rewrite and readable URLs. Domain-qualified routes still work (`/d/aps/s/acc_v1`).

### CP-4 [High] Six documents it cites don't exist

These are linked but missing:

- `APIRIPPLE_ROADMAP.md`
- `APIRIPPLE_SECURITY_AND_OPERATIONS.md` (cited about 8 times, including as the SSRF authority)
- `APIRIPPLE_VERIFICATION.md` (which is meant to define the release gates G0–G6)
- `decisions/ADR-001` to `ADR-004`

Links also point at `../plan/` and `../tasks/` paths where the files never lived.

**Impact:** the security and release-gate requirements the pack leans on are undefined.

**Fix:** v4 uses the v3 security register (`findings/security.md`, SEC-n) and the v3 definition of done (`24 §6.3`) as those authorities. Release gates are the A-milestone exit criteria in [36](36-roadmap.md).

### CP-5 [Medium] Three new numbering schemes, none reconciled with v3

The pack defines:

- `P0–P7` (multi-domain tasks)
- `D0–D5` (differentiation tasks)
- `R0–R5` (release stages)
- `G0–G6` (gates)

v3 already has `M0–M9`, `tests/test_r*` already uses `R`, and the pack's "M0–M6" migration sequence collides with v3's M0–M6 by name.

**Fix:** one milestone series, A0–A8, with a traceability table back to v3 and Copilot IDs ([36](36-roadmap.md) §3).

### CP-6 [Medium] Too much machinery for a single-user local tool

| Proposed | Assessment | v4 |
|----------|------------|----|
| `config_revisions` table with before/after JSON, actor, `If-Match` on every edit | Revision history for one local user | **Drop.** Keep a `revision` integer for a stale-tab 409. Store a redacted config snapshot on each run, which gives reproducibility (LF-10). |
| `Idempotency-Key` on POST runs | The per-source lock already returns 409 with the active run | **Drop** |
| `run_leases` with heartbeat and token | `sync_lock.py` exists | **Adapt:** make the lock key per source |
| Polymorphic `schedules` table with owner type and ID (no foreign key) | Adds a table SQLite can't constrain | **Adapt:** `schedule_json` column on `domains` and `sources` |
| 5 feature flags with interlocks (`APIRIPPLE_NEW_RUNNER_ENABLED`, …) | Two pipelines kept alive at once | **Adapt:** one migration with a dry run, a backup and a rehearsal (v3 lesson 2026-10-22), not long-lived flags |
| Separate `apiripple worker` process mode | No user need yet | **Defer** (team server) |
| Pack ZIP format with SHA-256 manifest, classification, secret scanner, ZIP-bomb guards | Big security surface before any pilot asks for sharing | **Defer.** A1 ships plain YAML source presets. |

### CP-7 [Medium] Seven concepts where four will do; cards duplicate the vault

The pack has domain, source, target, watchlist, signal, knowledge card and pack, with separate stores for cards and reviews. The product already has a Markdown vault with **tool-owned and user-owned regions** (`vault/regions.py`), which is exactly "observed facts versus TAS interpretation".

**Fix (D-5):** "Create insight" writes a vault note. The evidence block is tool-owned; interpretation, follow-up and tags are user-owned. Review state is a column on the change. Search, the editor, offline reading and Obsidian all work with no new code paths.

### CP-8 [Medium] The persona is too narrow for an agnostic product

The pack defines success as "for Technical Adoption Specialists". That works for a pilot cohort, but as a product thesis it contradicts the agnostic and scalable intent.

**Fix:** keep the TAS as the **pilot persona**. Position the product for anyone who depends on third-party APIs, such as integration engineers, SDK maintainers, developer advocates and solution architects ([31](31-product-and-brand.md) §2).

### CP-9 [Medium] The pack misses the real rename risk: identifiers persisted in user data

The pack says "leave `tas_sync` import path, add CLI alias" (correct), but it never lists the brand strings already written to disk and browsers:

- region markers `<!-- tas-sync:begin -->` in every note (`vault/regions.py:11-14`)
- the `.tas-sync-owned` marker file
- `platformdirs("tas-sync")` workspace paths
- 14 localStorage keys
- the `X-TAS-API-Token` header
- the RDF namespace `https://tas.local/ontology#`
- OS scheduler unit names
- Docker volume names

A naive rename orphans all of them.

**Fix:** [31](31-product-and-brand.md) §5 sets out a dual-read, write-new policy for each identifier.

### CP-10 [Medium] It omits v3 work and existing differentiators

The pack defers "push alerts" and "notification digests", but signed webhooks, in-app notifications and a `watchlist_items` table already exist (`notify/`, migration 006). It never mentions sinks (D-2), feeds, or the **MCP server**, which is the cheapest source-agnostic output in 2026.

**Fix:** v4 builds on `notify/` and watchlists, and moves MCP earlier (D-10).

### CP-11 [Medium] Mockup and connector model don't match

The mockup's "Documentation URLs" lists portal URLs (`aps.autodesk.com/en/docs/...`) with roles (Root, Docs, Reference, Guides) and a "Content type: HTML Documentation" dropdown. The APS connector actually syncs **CDN TOC JSON**, and `sources/resolver.py` already maps a portal URL to a TOC scope.

**Fix:** a target is a **user-facing URL plus a role**, and the connector resolves it to fetchable artifacts. This is what the resolver already does for APS. The connector type is **chosen at creation and then read-only**, because changing it would silently repurpose history (the pack itself says this, in conflict with its own mockup). See [34](34-ux-spec.md) UX4-4.

### CP-12 [Low] One scheduler owner: correct, and more urgent than the pack knew

The pack sees two owners. There are three:

- APScheduler in `serve`
- supercronic in Docker (`docker/crontab`: `0 3 * * 0 tas-sync run`)
- the OS scheduler installer (`schedule_install.py`)

**Fix:** D-8.

### CP-13 [Low] Planning artifacts are unversioned

`.copilot/` is gitignored, so the plan, the mockup and the icon kit live only on one disk. This is the same failure class as lesson 2026-10-19, where an unanchored `vault/` ignore rule hid source code.

**Fix:** move the brand assets into `web/public/brand/` in A1. Archive the pack after approval.

### CP-14 [Low] The mockup implies accounts and has dated data

The avatar ("SS") and "Save Changes" in the page header suggest a signed-in, form-wide save. The dates are April 2025.

**Fix:** the avatar becomes a **local profile** (display name for insight attribution, preferences) with no sign-in, which keeps LF-01. Saving moves to the existing dirty save bar pattern (v2/17) ([34](34-ux-spec.md)).

## 4. Disposition by document

| Copilot doc | Disposition | Absorbed into |
|-------------|-------------|---------------|
| PRODUCT_STRATEGY | **Adapt** (widen persona; keep "owns / doesn't own") | 31 |
| PRODUCT_VALIDATION | **Keep** (trim to the pilot gate) | 36 A8 |
| BUILD_VS_INTEGRATE | **Keep** | 33 §3 |
| LOCAL_FIRST_CONTRACT | **Keep** (LF-01…12 become tests) | 32 §8 |
| MULTI_DOMAIN_SPEC | **Adapt** (F1–F7 kept; identity per CP-3) | 32, 34 |
| ARCHITECTURE | **Rebase** (CP-1) | 32 |
| DATA_MODEL | **Rebase** (CP-2, CP-3, CP-6) | 32 §4 |
| CONNECTORS_AND_SYNC | **Keep** contract ideas and the publish algorithm; **rebase** on `adapters/` | 32 §3, §5 |
| SCHEDULING_AND_CONFIG | **Keep** semantics; **simplify** storage | 32 §6 |
| API_CONTRACTS | **Adapt** (real `/api/v1` routers with `response_model`; drop idempotency and `If-Match`) | 32 §7 |
| CHANGE_INTELLIGENCE | **Keep** (risk semantics, evidence, fingerprints) | 33 |
| TAS_WORKFLOWS | **Adapt** (W1, W2, W4, W6 kept; W3 cards become insight notes; W5 packs deferred) | 33, 34 |
| TEAM_PACK_FORMAT | **Defer** (A1 has YAML presets only) | 36 deferred |
| DASHBOARD_UX | **Adapt** (IA kept; graph stack corrected; tabs merged) | 34 |
| MIGRATION_AND_ROLLOUT | **Keep** backup, inventory and report; **drop** long-lived flags | 32 §9 |
| `apiripple-multi-domain-todo` (P0–P7) | **Replace** with A-milestones | 36 §3 |
| `apiripple-differentiation-todo` (D0–D5) | **Replace** with A-milestones | 36 §3 |
| Dashboard mockup | **Adopt as visual direction**, with the critiques in [34](34-ux-spec.md) §2 | 34, 35 |
| Icon kit (`apiripple-dark.svg`, png, ico) | **Adopt**; needs light and monochrome variants | 31 §4, 35 W1 |
