# Plan v3 — Production readiness, agnostic core, agents

Date: 2026-10-21 · Branch audited: `feat/graph-update` @ `a7645a7` · Status: **proposed — awaiting owner review. No source code changed.** Start with [20-assessment.md](20-assessment.md), then [25-roadmap.md](25-roadmap.md).

v3 starts from evidence, not checklists. Ten parallel audits examined the code, sandbox copies of the real data (`state.db` 324 MB, 6,328 notes, 89 MB raw HTML), the running app (Playwright), and the outside landscape. Three of them (pipeline, live journeys, visual and accessibility) were cut short by a usage limit. Their findings were completed from saved probe outputs and marked *partial*. Every finding has an ID, evidence (file:line or an observed result), a concrete fix, an effort estimate, and a way to prove the fix.

## Decisions (confirmed by the owner 2026-10-21)

| ID | Decision | Consequence for the plan |
|----|----------|--------------------------|
| D-1 | **Local-first now, team-ready later** | Harden the single-user tool: one-command install, secure defaults, OS-independent paths. Keep auth and storage behind interfaces so a shared server can be added later without a rewrite. No multi-user features in this plan's core milestones. |
| D-2 | **"Agnostic" = pluggable sources and pluggable outputs** | APS CDN becomes one `SourceAdapter` among others (OpenAPI first, then generic sites, Git Markdown, feeds). Obsidian becomes one output among others (plain Markdown, static-site formats, JSON, `llms.txt`). Notifier and AI-provider pluggability are secondary. |
| D-3 | **AI is opt-in, any provider, off by default** | MCP server so agents can query docs, endpoints and changes (no LLM needed). Optional LLM features (change summaries, Q&A with citations) through a small provider interface (OpenAI-compatible + Anthropic), with cost caps and caching. |

Carried forward from v2 (still valid): protected-region editing model; APS URL sync at any granularity; graph optional; weave-shadcn as the UI kit; removed pages archived to `_Archive/`; images linked to the CDN by default.

## Documents

| Doc | Purpose | Status |
|-----|---------|--------|
| [20-assessment.md](20-assessment.md) | Verdict, scorecard by area, cross-cutting root causes, top risks | Proposed |
| [findings/](findings/) | Curated per-area findings: 152 findings + 20 ideas, each with ID, evidence, fix, effort, verification | Complete (3 areas partial) |
| [21-target-architecture.md](21-target-architecture.md) | Source/output adapters, finishing the v2 data model, relationships layer, invariants, team-ready seams | Proposed |
| [22-ux-spec.md](22-ux-spec.md) | IA, first run, key screens (wireframes), visual and interaction standards, accessibility and performance budgets | Proposed |
| [23-agents-and-ai.md](23-agents-and-ai.md) | MCP server, `llms.txt`/skill exports, local hybrid search, optional LLM features and guardrails | Proposed |
| [24-production-readiness.md](24-production-readiness.md) | Secure defaults, install/workspace/upgrade, Docker, API contract, observability, reliability, CI gates, releases, docs | Proposed |
| [25-roadmap.md](25-roadmap.md) | Milestones M0–M9 with exit criteria; every finding ID mapped; open questions | Proposed |

### Findings files

| File | Prefix | Area |
|------|--------|------|
| [findings/security.md](findings/security.md) | SEC | Threat model, CSRF/DNS rebinding, SSRF, XSS, vault API, Cypher, dependencies |
| [findings/platform.md](findings/platform.md) | PLAT | API contract, auth wiring, jobs, scheduler, SSE, config, logging, CLI |
| [findings/graph.md](findings/graph.md) | GRAPH | Ontology, projection, Neo4j, exports, Explore UI |
| [findings/frontend.md](findings/frontend.md) | FE | Architecture, bundle, editor integrity, a11y in code, tests |
| [findings/quality-ops.md](findings/quality-ops.md) | OPS | Tests, CI, packaging, Docker, repo hygiene, docs, DX |
| [findings/research-landscape.md](findings/research-landscape.md) | IDEA | Comparable tools, APS specifics, ranked ideas |
| [findings/pipeline.md](findings/pipeline.md) | PIPE | Identity, reparse, versions, diff accuracy, renderer fidelity, title drift (partial audit) |
| [findings/vault.md](findings/vault.md) | VAULT | Writer, adoption, protected regions, Obsidian compatibility, vault API, performance |
| [findings/ux.md](findings/ux.md) | UX | Live journeys, visual design, accessibility (axe ×48), dialogs (partial audit) |

## How to use this plan

- **Severity**: Critical = data loss/corruption, security exposure, or core product broken · High = wrong output, major feature broken, production blocker · Medium = degraded with a workaround · Low = polish/hygiene.
- **Effort**: S ≤ ½ day · M 1–2 days · L 3–5 days · XL > 5 days (one developer, including tests).
- **Done means proven** (lessons 2026-10-14): a finding is closed only when its *Verify* step passes in CI — not when a checkbox is ticked.
- Track implementation in [`docs/tasks/todo.md`](../../tasks/todo.md); record corrections in [`docs/tasks/lessons.md`](../../tasks/lessons.md).

## Relationship to earlier plans

- `docs/plan/00–03` (v1) — history.
- `docs/plan/v2/10–17` — architecture and UI specs that v3 completes. Several v2 items are marked done but are not implemented or not wired (see [20-assessment.md §4](20-assessment.md#4-v2-items-marked-done-that-are-not)); v3 reopens them by ID instead of re-planning them.
