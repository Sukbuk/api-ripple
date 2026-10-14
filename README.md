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

From the repo root (set `TAS_NEO4J_PASSWORD` in `.env` for Neo4j):

```bash
docker compose -f docker/docker-compose.yml up -d --build
```

If the image build fails with `CERTIFICATE_VERIFY_FAILED` when talking to PyPI (common behind corporate SSL inspection), export your Windows trust chain into `docker/certs/` then rebuild:

```powershell
.\docker\export-corporate-ca.ps1
docker compose --env-file .env -f docker/docker-compose.yml up -d --build
```

See [docker/certs/README.md](docker/certs/README.md).

If Docker cannot reach `files.pythonhosted.org` (common on corporate networks), build wheels on the host then use an offline image install:

```powershell
.\docker\export-corporate-ca.ps1
.\docker\prepare-wheelhouse.ps1
docker compose --env-file .env -f docker/docker-compose.yml up -d --build
```

| Service | Role |
|---------|------|
| `tas-sync` | Weekly cron (`supercronic`) → `tas-sync run` |
| `dashboard` | Control plane at http://127.0.0.1:8765 |
| `neo4j` | Graph mirror for NVL + Cypher (Enterprise licence) |

Volumes: `tas-data` (SQLite, raw HTML), `tas-vault` (Obsidian vault). Staging lives at `/vault/.tas-sync-staging` on the vault volume so merges do not require cross-volume renames.

Healthcheck: `tas-sync doctor` inside the cron container.

See [docs/plan/SPEC.md](docs/plan/SPEC.md) for architecture and configuration.

## Dashboard

```bash
tas-sync serve
```

Open http://127.0.0.1:8765 for the weave-shadcn control plane: graph explorer (Neo4j NVL with SQLite fallback), Cypher console, jobs, schedule, sources, and settings.

Optional Neo4j for full graph visualization:

```bash
docker compose --env-file .env -f docker/docker-compose.yml up -d neo4j
tas-sync graph rebuild
tas-sync graph push-neo4j
```

Offline re-parse and graph rebuild (no network):

```bash
tas-sync reparse
tas-sync graph rebuild
```

Rebuild the web UI after frontend changes (output is **gitignored**; Docker builds it in the image):

```bash
cd web && npm install && npm run build
```

Feature flags (`config/settings.yaml` or env): `TAS_FEATURE_GRAPH`, `TAS_FEATURE_NEO4J`. When graph is off, Explore hides Graph/Ontology/exports; **Links** (wikilinks) stays on.

CI: GitHub Actions runs pytest, ruff, web typecheck/test/build, OpenAPI drift check, and Docker build (see `.github/workflows/ci.yml`).
