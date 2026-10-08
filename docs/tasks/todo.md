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
