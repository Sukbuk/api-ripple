# Plan v2 — Architecture & UX Overhaul

Date: 2026-10-14 · Status: **proposed — awaiting review (plans only, no code changed)**

| Doc | Purpose |
|-----|---------|
| [10-second-opinion.md](10-second-opinion.md) | Evidence-backed review: what is broken, why the P0–P5 plan/tests missed it, critique of docs 00–03 |
| [11-target-architecture.md](11-target-architecture.md) | Backend/data redesign: vault contract, stable identity, versioned documents, staged pipeline, manifest vault writer, protected regions, diff v2, URL targets, API v2, graph plugin, migration |
| [12-ui-ux-spec.md](12-ui-ux-spec.md) | New IA; Vault workspace (tree/tabs/editor/preview/inspector), Changes timeline + diff viewer, Add-from-URL sync, frontend architecture & adapters, quality gates |
| [13-weave-shadcn-upstream.md](13-weave-shadcn-upstream.md) | Upstream fixes for weave-shadcn 1.1.0 and how tas-sync consumes it |
| [14-roadmap.md](14-roadmap.md) | Phases R0–R9 with exit criteria, feature-parity matrix, verification strategy, open decisions, risks |
| [15-vault-contract-v2.md](15-vault-contract-v2.md) | Vault contract v2 summary (golden-test reference) |
| [16-vault-ui-enhancement.md](16-vault-ui-enhancement.md) | Vault UI bug audit + phased enhancement plan (V0–V4) and cross-app UI suggestions |

## Decisions (confirmed 2026-10-14)
1. **Editing model:** protected regions — generated section tool-owned (read-only in the UI), user section + user frontmatter preserved; user-owned files never touched by sync.
2. **URL sync scope:** APS docs at any granularity — paste a portal/CDN URL or TOC id → whole API, subtree, or single page; sync now or schedule.
3. **Graph features:** kept for parity but optional (lazy Explore module; SQLite default, Neo4j opt-in); core never depends on them.
4. **weave-shadcn:** fixed upstream and vendored as a versioned tarball; editor/diff/tree are app-side adapters themed with weave tokens.
5. **Removed pages:** moved to `_Archive/` with `status: removed` (D1).
6. **Images:** linked to the APS CDN by default; optional download into `_Assets/` (D2).

## Relationship to v1 plans
`00-roadmap.md`, `01-bug-audit.md` remain as history. `02-job-progress-spec.md` stays valid with corrections in 11 §9. `03-ui-ux-spec.md` principles/state/a11y/responsive/validation remain valid; its IA and page list are superseded by 12.
