# tas-sync

Weekly sync of [Autodesk Platform Services](https://aps.autodesk.com/developer/documentation) API documentation into an Obsidian knowledge vault, with semantic change detection.

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
tas-sync doctor
tas-sync run --source oauth_v2
tas-sync run
```

## Docker

```bash
docker compose -f docker/docker-compose.yml up -d
```

See [docs/plan/SPEC.md](docs/plan/SPEC.md) for architecture and configuration.

## Dashboard

```bash
tas-sync serve
```

Open http://127.0.0.1:8765 for the weave-shadcn control plane: graph explorer (Neo4j NVL), Cypher console, jobs, schedule, sources, and settings.

Optional Neo4j (Enterprise) for graph visualization:

```bash
# set TAS_NEO4J_PASSWORD in .env first; NEO4J_AUTH only applies when the volume is first created
docker compose --env-file .env -f docker/docker-compose.yml up -d neo4j
tas-sync graph rebuild
tas-sync graph push-neo4j
```

Offline re-parse and graph rebuild (no network):

```bash
tas-sync reparse
tas-sync graph rebuild
```

Rebuild the web UI after frontend changes:

```bash
cd web && npm install && npm run build
```
