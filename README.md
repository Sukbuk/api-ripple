# tas-sync

Weekly sync of [Autodesk Platform Services](https://aps.autodesk.com/developer/documentation) API documentation into an Obsidian knowledge vault, with semantic change detection.

Architecture and v2 design: [`docs/plan/v2/`](docs/plan/v2/) and [`docs/plan/SPEC.md`](docs/plan/SPEC.md).

## Local development (from scratch)

### Prerequisites

| Tool | Version |
|------|---------|
| Python | 3.11+ |
| Node.js | 20+ (22 recommended for parity with CI/Docker) |
| npm | comes with Node |

Optional: [Docker](https://docs.docker.com/) for Neo4j and production-like deploys.

### 1. Clone and Python environment

From the repo root:

```powershell
# Windows
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

```bash
# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. Configuration

Defaults live under `config/` (override with env vars prefixed `TAS_`):

| Path | Purpose |
|------|---------|
| `config/sources.yaml` | Which APS doc APIs to sync (TOC URLs, enable flags) |
| `config/settings.yaml` | Concurrency, vault paths, Neo4j, feature flags |

On first run, SQLite and data files are created under `data/` (or `TAS_DATA_DIR`). The Obsidian vault defaults to `./vault` (or `TAS_VAULT_DIR`). Tool-owned dirs get a `.tas-sync-owned` marker automatically when sync runs.

Check sources reach the CDN:

```bash
tas-sync doctor
```

### 3. Build the dashboard (required)

The web UI is **not** committed to git. Build it once before `serve`:

```bash
cd web
npm ci
npm run build
cd ..
```

Output goes to `source/apiripple/web/static/` (gitignored). If you skip this step, `tas-sync serve` still starts the API but shows a “bundle missing” page.

### 4. Run the dashboard

```bash
tas-sync serve
```

Open **http://127.0.0.1:8765**.

### UI development (hot reload)

Run the API and Vite dev server together so you do not need `npm run build` after every change:

```powershell
$env:TAS_DISABLE_API_AUTH = "1"
tas-sync serve
```

In a second terminal:

```bash
cd web
npm run dev
```

Open **http://127.0.0.1:5173** (API calls proxy to `:8765`).

Preview a sync without writing the vault:

```bash
tas-sync run --plan --source oauth_v2
```

On startup the console prints an API token. The browser loads it from `GET /api/system/session` and sends `X-TAS-API-Token` on API calls.

For local dev only (no token):

```powershell
$env:TAS_DISABLE_API_AUTH = "1"
tas-sync serve
```

Bind on all interfaces (e.g. LAN testing):

```bash
tas-sync serve --host 0.0.0.0
```

### 5. First sync (optional but recommended)

Sync one API first (faster smoke test):

```bash
tas-sync run --source oauth_v2
```

Full sync of all enabled sources:

```bash
tas-sync run
```

Progress and cancel: dashboard **Activity** / job tray, or `POST /api/jobs` with `{ "kind": "sync" }`.

After at least two runs, **Changes** and diffs populate. Open **Vault** in the UI to browse notes.

### 6. Optional: Neo4j + graph explorer

Graph features use SQLite by default. For NVL + Cypher against Neo4j:

1. Set `TAS_NEO4J_PASSWORD` (and optionally `feature_neo4j: true` in `config/settings.yaml`).
2. Start Neo4j: `docker compose -f docker/docker-compose.yml up -d neo4j`
3. `tas-sync graph rebuild`
4. `tas-sync graph push-neo4j`

Disable graph plugin entirely: `TAS_FEATURE_GRAPH=0` or `feature_graph: false` in settings (Links view still works).

### 7. Verify

```bash
pytest tests/ -q
cd web && npm run typecheck && npm test
```

### Troubleshooting

| Issue | What to do |
|-------|------------|
| Dashboard 503 / “bundle missing” | `cd web && npm ci && npm run build` |
| 401 on API | Copy token from `serve` output or set `TAS_DISABLE_API_AUTH=1` |
| Empty vault after sync | Run `tas-sync doctor`; check enabled sources; inspect job logs in UI |
| Neo4j / Cypher 503 | Start compose Neo4j service; set password env; enable `feature_neo4j` |

---

## Quick CLI reference

```bash
tas-sync doctor          # validate configured sources
tas-sync discover        # count pages per source
tas-sync run             # full sync pipeline
tas-sync reparse         # re-render from stored HTML (offline)
tas-sync graph rebuild   # SQLite knowledge graph
tas-sync serve           # API + dashboard on :8765
```

## Docker (cron + dashboard in containers)

From the repo root (set `TAS_NEO4J_PASSWORD` in `.env` for Neo4j):

```bash
docker compose -f docker/docker-compose.yml up -d --build
```

The image **builds the web UI** in a Node stage; you do not need a local `npm run build` for Docker.

Corporate SSL / offline PyPI: see [docker/certs/README.md](docker/certs/README.md) and `docker/prepare-wheelhouse.ps1`.

| Service | Role |
|---------|------|
| `tas-sync` | Weekly cron (`supercronic`) → `tas-sync run` |
| `dashboard` | Control plane at http://127.0.0.1:8765 |
| `neo4j` | Graph mirror for NVL + Cypher (Enterprise licence) |

Volumes: `tas-data` (SQLite, raw HTML), `tas-vault` (Obsidian vault).

## Visual Studio

Open **`apiripple.sln`** (Python development workload) or use **File → Open → Folder** on the repo root. The solution loads `apiripple.pyproj` (package + tests, startup `source\apiripple\cli.py` with `serve` and `TAS_DISABLE_API_AUTH=1`). Project **Python** menu commands: **pip install -e .[dev]** and **web: npm ci && build**.

Committed profiles:

| File | Purpose |
|------|---------|
| `launch.vs.json` | F5 debug targets (`tas-sync serve`, `doctor`, plan sync) |
| `tasks.vs.json` | Build / Rebuild tasks (editable Python install, `web` npm build) |

1. Run **Build → Full dev build (Python + dashboard)** once (or the individual build tasks).
2. In the debug dropdown, choose **tas-sync serve (API + dashboard)** and press F5.
3. Set the Python environment to `.venv\Scripts\python.exe` if the default interpreter is wrong (**View → Other Windows → Python Environments**).

`TAS_DISABLE_API_AUTH=1` is set on the serve profile so the dashboard works without copying the API token. For UI hot reload, start **Run Web: npm run dev (Vite)** from a file’s context menu while the API is running, then open http://127.0.0.1:5173.

## Frontend development

After UI changes:

```bash
cd web && npm install && npm run build
```

Restart `tas-sync serve` to pick up new static assets.

Feature flags: `feature_graph` / `feature_neo4j` in `config/settings.yaml`, or `TAS_FEATURE_GRAPH` / `TAS_FEATURE_NEO4J`.

CI: `.github/workflows/ci.yml` (pytest, ruff, web build, OpenAPI drift, Docker).
