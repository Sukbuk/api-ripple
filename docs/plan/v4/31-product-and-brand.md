# 31: Product and brand: APIRipple

Status: **proposed** · Builds on [v3/20-assessment.md §2](../v3/20-assessment.md) (positioning) and Copilot `PRODUCT_STRATEGY` ([30](30-copilot-review.md) CP-8)
Decisions in scope: D-1 (local-first), D-2 (pluggable sources and outputs), D-4 (rename everything now, with shims), D-5 (four concepts)

## 1. Thesis

**APIRipple is a local-first API change intelligence workspace.** It watches the documentation, contracts and release channels of the APIs you depend on. It tells you what meaningfully changed, with evidence, and lets you follow the connections from a change to the endpoints, scopes, SDKs and guides it touches.

Tagline (working): **"Know what changed. Follow the connections."**

Fetching the current page is a commodity. The value is **history, semantic diffs, honest risk labels, relationships, and getting the answer where you work**: the dashboard, an Obsidian vault, a webhook or an AI agent through MCP.

**Success metric:** the time from a provider change to a well-supported action. The number of pages synced is not a success metric.

## 2. Who it is for

| Persona | Job | First-class in |
|---------|-----|----------------|
| **Technical Adoption Specialist** (pilot cohort) | Stay current across several API ecosystems; brief before customer meetings | A8 pilot |
| Integration engineer | Know before a dependency breaks the integration | A5, A6 |
| SDK or connector maintainer | Detect contract drift between docs, OpenAPI and SDK releases | A5 (drift), A6 |
| Developer advocate or solution architect | Explain changes to others with citations | A6 insights, A7 MCP |
| AI agent working for any of the above | Query current and historical docs and changes without scraping | A7 |

APS is the **first domain**, not the product. A clean install must be useful with zero Autodesk sources (Copilot F7, acceptance scenario 7).

## 3. Scope boundaries

**APIRipple owns:**

- the domain, source and target registry, schedules and bounded fetch;
- immutable local evidence;
- normalized changes with risk and provenance;
- watchlists, the review inbox and insight notes;
- the relationship graph;
- outputs (vault, feeds, webhooks, MCP, `llms.txt`).

**APIRipple doesn't own:**

- general website monitoring with browser automation (benchmark changedetection.io instead);
- an API client or request runner;
- a developer portal or API governance;
- autonomous "this breaks your customer" claims;
- required AI;
- accounts or cloud sync in 1.x (D-1).

## 4. Brand

| Element | Value | Notes |
|---------|-------|-------|
| Name | **APIRipple** | Interim (D-4). Written exactly this way in prose; `apiripple` in identifiers. Never "API Ripple" or "ApiRipple". |
| Tagline | Know what changed. Follow the connections. | Sentence case, two sentences |
| Mark | Yellow source dot, three white ripple arcs on a black rounded square | `.copilot/img/apiripple-dark.svg` |
| Accent | `#EEEF10` (ripple yellow) | **Fill only on dark surfaces.** Text colour is never used on white (contrast ratio about 1.2:1). See [35](35-weave-shadcn-plan.md) W1. |
| Surfaces | Dark: near-black `#0B0B0C` to `#1A1A1C`. Light: white `#FFFFFF` to `#F2F2F3`. | New weave schemes **ADSK Black** (`adsk-black`) and **ADSK Light** (`adsk-light`) ([35](35-weave-shadcn-plan.md) W2). The app follows the OS setting. |
| Type | Weave default (Artifakt Element) with a system fallback | The mockup's Inter look is close. No new font licence is needed. |

**Asset work (BR-1):**

- Move the kit to `web/public/brand/`.
- Add the variants below.
- Add `<link rel="icon">` and a web manifest.
- Add the mark to the `TopNav` logo slot and the CLI banner.

| Asset | File | Status |
|-------|------|--------|
| Dark mark | `apiripple-dark.svg`, `apiripple-dark-256.png`, `apiripple-dark.ico` | Exists in the kit |
| Light variant | White tile, black arcs, yellow dot with a dark outline for contrast | To create |
| Monochrome mark | `currentColor` | To create |
| Favicon set | 16, 32 and 180 px | To create |

**Before any use outside the team:** confirm the final name with Autodesk brand and legal. Nothing in the plan depends on "APIRipple" being permanent.

## 5. Rename strategy

The owner chose to **rename everything now** (D-4, 2026-10-26). The plan keeps both renames cheap:

1. Every user-visible string reads from one constant.
2. Every persisted identifier gets a **read-old, write-new** shim.
3. The Python package rename is one mechanical commit (`git mv` plus an import rewrite) **landed first**, before any other v4 work, so it can't conflict with in-flight branches.

### 5.1 Layers

| ID | Layer | Today | A1 action | Compatibility |
|----|-------|-------|-----------|---------------|
| BR-2 | Display strings (title, TopNav, sidebar, CLI help, FastAPI title, docs, emails and webhooks) | "TAS Sync", "tas-sync dashboard" in about 10 places | Route through `source/apiripple/brand.py` (`APP_NAME`, `APP_SLUG`, `TAGLINE`, `VERSION`) and `web/src/brand.ts` | None needed |
| BR-3 | Distribution and CLI | `name = "tas-sync"`, script `tas-sync` | Distribution `apiripple`; scripts `apiripple` **and** `tas-sync` | `tas-sync` prints a one-line deprecation notice and keeps working through 1.x |
| BR-4 | Environment variables | `TAS_*` (31 distinct) | `APIRIPPLE_*` is primary | Settings read `APIRIPPLE_X`, then `TAS_X`, and warn once per process if the legacy name is used |
| BR-5 | HTTP auth header | `X-TAS-API-Token` | `X-APIRipple-Token` | Middleware accepts both through 1.x |
| BR-6 | OpenAPI schema extensions | `x-tas-group`, `x-tas-secret`, `x-tas-locked-by-env` | `x-apiripple-*` | The web client reads both for one release |
| BR-7 | Vault region markers | `<!-- tas-sync:begin v= sha= -->` | Write `<!-- apiripple:begin … -->` **only when the note is rewritten anyway** | The parser accepts both **permanently** (cheap). The user's vault never gets a rename-only diff. |
| BR-8 | Owned-dir marker | `.tas-sync-owned` | Write `.apiripple-owned` | Accept either; never delete the old one silently |
| BR-9 | Workspace directory | `platformdirs("tas-sync", "tas")` | `platformdirs("apiripple")` | On first start, if only the old directory exists, run `apiripple workspace migrate`: dry run, then backup, then move, then verify (lesson 2026-10-22). Until it runs, use the old path read-write and show a banner. |
| BR-10 | Browser storage | 14 keys (`tas-sync-*`, `tas-*-v1`), BroadcastChannel `tas-sync-sse-v1` | `apiripple-*` | A one-shot `migrateStorageKeys()` runs at boot, copies the values and leaves the old keys for one release |
| BR-11 | RDF namespace | `https://tas.local/ontology#` | `urn:apiripple:ontology#` | Derived data: bump `ONTOLOGY_VERSION` so exports regenerate |
| BR-12 | OS scheduler units | `tas-sync-weekly`, `com.tas-sync.run.plist`, `tas-sync-run.timer` | Superseded by D-8 (see [32](32-target-architecture.md) §6) | `apiripple schedule uninstall --legacy` removes the old units |
| BR-13 | Docker | Service `tas-sync`, volumes `tas-data`/`tas-vault`, user `tassync` | Rename the service and user; remove supercronic | **Keep the volume names**: renaming a volume orphans user data. Document `external: true` for a later move. |
| BR-14 | User agent | `tas-sync/0.1` | `APIRipple/<version> (+repo URL)` | None |
| BR-15 | Python import path, `.sln`/`.pyproj`, logger name, package data | `tas_sync` (733 refs in 156 files), `tas-sync.sln`, `tas-sync.pyproj`, logger `tas_sync` | **A1, first commit.** `source/tas_sync` → `source/apiripple`; rewrite imports and string references (`"tas_sync.web.app:app"`, package data); rename `.sln`/`.pyproj`; logger `apiripple` | A `source/tas_sync/__init__.py` shim re-exports `apiripple` and emits `DeprecationWarning`; it's removed at 2.0. The GitHub repo rename is an owner action (GitHub redirects the old URL). |

### 5.2 Verify

- `rg -i "tas[-_ ]sync|TAS Sync"` over `source/`, `web/src` and the docs returns only:
  - `brand.py` legacy aliases,
  - compatibility shims with a `# legacy-brand` comment,
  - history docs.

  A CI script enforces the allowlist.
- Golden vault test: a vault written by the old version, then synced by the new one, shows **zero changed bytes** in notes whose content didn't change.
- A workspace migration rehearsal on a copy of the real data dir records before and after counts in the PR.
