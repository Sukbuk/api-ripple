# APS Documentation Sync — Specification

## Goal

Weekly sync of Autodesk Platform Services (APS) API documentation into an Obsidian vault with semantic change detection.

## Data sources

| Layer | URL pattern |
|-------|-------------|
| TOC JSON | `https://developer.doc.config.autodesk.com/bPlouYTd/{source_id}.json` |
| Page HTML | `https://developer.doc.autodesk.com/bPlouYTd/{cdn_source}` |
| Portal (link only) | `https://aps.autodesk.com/en/docs/...` |

The public portal SPA returns HTTP 406 to automated clients; scraping uses the static CDN only.

## CLI

- `tas-sync doctor` — validate configured TOC sources
- `tas-sync discover` — count discoverable pages
- `tas-sync run` — full sync pipeline

Environment prefix: `TAS_` (see `source/tas_sync/config.py`).

## Pipeline

1. Walk TOC JSON for each enabled source in `config/sources.yaml`
2. Conditional GET pages (ETag / Last-Modified) with bounded concurrency
3. Parse HTTP reference pages into structured models; prose pages via markdownify
4. Semantic diff vs previous snapshot in SQLite
5. Render Markdown + YAML frontmatter to staging
6. Merge tool-managed vault folders (`APS`, `_Changes`, `_Dashboards`, `_Meta`) when success ratio ≥ threshold (default 95%); user files at vault root (e.g. `.obsidian/`) are preserved
7. Write weekly digest under `_Changes/` and JSON report under `data/reports/`

## SDK tracking

- GitHub releases for APS SDK repos
- Content digests of files in `autodesk-platform-services/aps-sdk-openapi`

## v2 plan

Authoritative v2 architecture and roadmap: `docs/plan/v2/` (supersedes `docs/plan/00–03` for IA, vault contract, and packaging). Legacy P0–P5 notes remain for history.

## v3 plan (proposed, 2026-10-22)

Evidence-based production-readiness plan: `docs/plan/v3/` (assessment, 152 findings, agnostic source/output architecture, UX v3, agents and AI, production readiness, roadmap M0–M9). Note that parts of this SPEC are inaccurate today (for example, the API token is *not* enforced on loopback by default; see `docs/plan/v3/findings/platform.md`). They will be corrected when v3 M1/M5 land.

## Deployment

Docker image with `supercronic` runs `tas-sync run` weekly (see `docker/`).

## Local dashboard

- `tas-sync serve` — FastAPI control plane on port 8765 with weave-shadcn React UI (static bundle under `source/tas_sync/web/static/`)
- Settings persisted in `config/settings.yaml` (overridden by `TAS_*` env vars)
- Job queue API: sync, reparse, graph rebuild, Neo4j push, export (SSE progress via `/api/events`)
- `tas-sync reparse` — rebuild snapshots from `data/raw/` without network
- `tas-sync graph rebuild` — ontology v2 projection into SQLite `entities` / `edges` (+ FTS5, PageRank)
- `tas-sync graph push-neo4j` — mirror graph into Neo4j Enterprise (Docker) for NVL explorer + Cypher console
- `tas-sync graph export <graphml|jsonld|turtle|cypher>` — interchange formats

Ontology registry: `source/tas_sync/ontology/schema.py` (`ONTOLOGY_VERSION`). Schedule state in SQLite `app_state`; APScheduler job store uses the same DB file.

## Security model (local dashboard)

- Single-user localhost: API binds to `ui_bind_host` (default `127.0.0.1`).
- Optional `TAS_API_TOKEN` (auto-generated if unset) sent as `X-TAS-API-Token`; disable checks with `TAS_DISABLE_API_AUTH` for dev only.
- Host/Origin middleware blocks DNS-rebinding style requests when auth is enabled.
- Cypher and graph Neo4j paths are read-only with row/time limits.

## Job model

- One active worker; `POST /api/jobs` returns `409 job_active` when busy.
- Kinds: `sync`, `reparse`, `graph_rebuild`, `neo4j_sync`, `export`.
- Progress via SSE (`/api/events`) with replay + heartbeat; `job_logs` retained 14 days (max 5k rows/job).
- Cross-process `sync` lock in `app_state` prevents concurrent staging wipes (CLI + cron + dashboard).

## Docker

- Image sets `TAS_CONFIG_DIR=/app/config` (bundled `config/` + `vault-templates/`).
- Staging defaults to `/vault/.tas-sync-staging` on the vault volume (same filesystem).
- `docker compose` services: `tas-sync` (cron), `dashboard` (`tas-sync serve`), `neo4j` (optional Enterprise).
