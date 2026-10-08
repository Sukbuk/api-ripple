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
6. Atomic swap into vault when success ratio ≥ threshold (default 95%)
7. Write weekly digest under `_Changes/` and JSON report under `data/reports/`

## SDK tracking

- GitHub releases for APS SDK repos
- Content digests of files in `autodesk-platform-services/aps-sdk-openapi`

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
