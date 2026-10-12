# tas-sync implementation tasks

## Web UI revamp (2026-10-07)

- [x] Persist settings in `config/settings.yaml` + schema endpoint + sources CRUD
- [x] Jobs, schedule persistence, SSE, split routers, SPA catch-all
- [x] Ontology v2 + PageRank + `ONTOLOGY_VERSION`
- [x] Neo4j Docker service, mirror, Cypher API, `graph push-neo4j`
- [x] weave-shadcn frontend (NVL graph, pages, app shell)
- [x] pytest + web build + docs

## Review

Web UI revamp delivered per plan:

- Backend: layered settings (`env` > `yaml`), job manager, persisted schedule in `app_state`, Neo4j read APIs, ontology v2 projection.
- Frontend: Vite 6 + Tailwind v4 + `@adsk/weave-shadcn` (local `weave-shadcn` build), routed feature pages, NVL graph explorer with inspector.
- Verification: `pytest` (6 tests), `cd web && npm run build` succeeds.

Neo4j requires `TAS_NEO4J_PASSWORD` and Enterprise image from `docker compose` before the graph/Cypher views connect.

## Audit, fixes & UI modernisation plan (2026-10-12)

Plan docs: `docs/plan/00-roadmap.md` (index), `01-bug-audit.md`, `02-job-progress-spec.md`, `03-ui-ux-spec.md`.
Status: planning complete, **awaiting review before implementation**.

- [x] Backend + frontend audit (read-only)
- [x] Job progress / toast / cancel spec
- [x] UI/UX modernisation spec (weave-shadcn tokens)
- [x] Phased roadmap
- [ ] P0 Safety & correctness foundation
- [ ] P1 Job progress platform (backend)
- [ ] P2 Frontend foundation
- [ ] P3 Shell + Job Tray + toasts + Overview/onboarding
- [ ] P4 Page upgrades
- [ ] P5 Data quality, Docker, hardening, docs
