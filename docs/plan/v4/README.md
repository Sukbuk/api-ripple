# Plan v4: APIRipple

Date: 2026-10-26 · Branch: `feat/plan-v4` @ `03a2339` · Status: **docs approved by the owner 2026-10-26; A1 implemented locally, awaiting CI proof (see `docs/tasks/todo.md`).**

v4 turns tas-sync into **APIRipple** (interim name): a local-first, source-agnostic **API change intelligence** workspace. It collects documentation and contracts from many API providers, detects meaningful changes with evidence, and connects them to the concepts a person integrating those APIs cares about.

v4 is built from three inputs:

1. **The code as it is today.** Three parallel audits were run on 2026-10-26: backend architecture, v3 plan status against the code, and weave-shadcn with the web UI.
2. **The v3 plan** ([../v3/](../v3/)). Its direction mostly holds, but its milestones M1–M6 are marked done in `docs/tasks/todo.md` and the code shows them only partly done.
3. **The Copilot APIRipple plan pack** (`.copilot/plans/`, 17 docs, plus the dashboard mockup and icon kit). This is reviewed in [30-copilot-review.md](30-copilot-review.md), and its useful parts are absorbed into the docs below.

Start with [30-copilot-review.md](30-copilot-review.md), then [36-roadmap.md](36-roadmap.md).

## Decisions

v3 decisions D-1 to D-3 still apply. v4 adds the decisions below, numbered on from D-3. D-4, D-5 and D-9 were confirmed by the owner on 2026-10-26 (D-4 and D-9 as amended); the rest use the recommended default until answered.

| ID | Decision | Consequence |
|----|----------|-------------|
| D-4 | **Rename everything now** (owner, 2026-10-26). The Python package becomes `apiripple`, along with the distribution, CLI, `APIRIPPLE_*` env vars, header, markers, storage keys, `.sln`/`.pyproj` and Docker. A `tas_sync` shim package, the `tas-sync` CLI and `TAS_*` env vars stay as deprecated aliases through 1.x, and persisted markers stay dual-read. User-visible strings still go through `brand.py` and `brand.ts`. | One consistent name in code and data. If the interim name changes again, display strings are one file and identifiers repeat the same mechanical rename. |
| D-5 | **Confirmed.** **Hierarchy: workspace → domain → source → target.** Watchlists are saved filters that cut across domains. There is **no separate knowledge-card store**: insights are vault notes created from a change. | 4 core concepts instead of the Copilot pack's 7. The existing protected-region model is reused for "facts vs. interpretation". |
| D-6 | **SQLite registry is authoritative.** YAML is import/export/bootstrap only. Source IDs are **immutable slugs** that are unique across the workspace, not UUIDs. | Existing `page_id = "{source_id}:{chain}"` for 6,328 pages stays valid with no rewrite. |
| D-7 | **Change intelligence evolves the existing `changes` table.** It adds operation, technical risk, evidence and review state, instead of a parallel `signals` store. | One change feed. No false "breaking" claims without a structured rule. |
| D-8 | **One scheduler owner.** The in-process APScheduler, fed from per-source schedules in SQLite, is the only owner. Docker supercronic is removed, and the OS-scheduler installer becomes a "keep the app running" helper. | Three competing schedulers today become one. |
| D-9 | **weave-shadcn stays the default UI kit and gains a brand/accent dimension.** APIRipple ships as a brand preset plus two new schemes, **ADSK Black** and **ADSK Light** (owner, 2026-10-26), along with chart and severity tokens and about 12 new components. The app follows the OS light/dark setting: ADSK Light in light mode, ADSK Black in dark mode. Autodesk HIG blue remains weave's default brand. | Matches the mockup without forking the kit. Other apps are unaffected. |
| D-10 | **Agent access (MCP) moves ahead of UX polish.** It is read-only and needs no LLM. | It is the cheapest and most source-agnostic "front door", and it reuses the query layer. |

## Documents

| Doc | Purpose | Status |
|-----|---------|--------|
| [30-copilot-review.md](30-copilot-review.md) | Professional critique of the `.copilot/` pack: strengths, defects, a disposition for every doc (keep, adapt, defer, drop) | Proposed |
| [31-product-and-brand.md](31-product-and-brand.md) | Positioning, personas, scope boundaries, naming, and the rename strategy including persisted identifiers | Proposed |
| [32-target-architecture.md](32-target-architecture.md) | Registry, the full connector contract, per-source runs/publish/schedule, data-model deltas reconciled with v3 | Proposed |
| [33-change-intelligence.md](33-change-intelligence.md) | Change model, risk semantics, evidence, watchlists, review inbox, insight notes, notifications | Proposed |
| [34-ux-spec.md](34-ux-spec.md) | IA and screens derived from the mockup, with design critique; light and dark themes; accessibility | Proposed |
| [35-weave-shadcn-plan.md](35-weave-shadcn-plan.md) | Library changes: brand layer, scheme, tokens, components, v2/13 debts, release 1.2.0 | Proposed |
| [36-roadmap.md](36-roadmap.md) | Milestones A0–A8 with exit criteria, traceability to v3 and Copilot IDs, open questions | Proposed |

## Conventions

- Same rules as v3: severity Critical/High/Medium/Low, effort S/M/L/XL, **"done means proven"** (tick a box only with a CI run link where its *Verify* passed).
- v4 IDs use the following prefixes:

  | Prefix | Meaning |
  |--------|---------|
  | `A` | Milestones |
  | `CP` | Copilot review findings |
  | `BR` | Brand and rename |
  | `ARC` | Architecture |
  | `CI` | Change intelligence |
  | `UX` | Screens (`UX4-n` to avoid clashing with the v3 `UX-n` IDs) |
  | `W` | weave-shadcn |

- v4 follows Autodesk editorial style: sentence case and unspaced dashes. Earlier sets are left as written.

## Relationship to earlier plans and to `.copilot/`

- **v3 is not superseded wholesale.** Items still open (M2 snapshot retirement, M3 seams, M7 MCP, M8 OpenAPI) are re-planned here by ID. v3 findings (SEC, PLAT, PIPE and so on) remain the defect register.
- **`.copilot/` is gitignored** (`.gitignore:31`), so it isn't version-controlled. After approval, the brand assets move to `web/public/brand/` (A1). The Copilot docs can then be archived or deleted, because v4 records what was taken from each.
