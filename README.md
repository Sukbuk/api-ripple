# APIRipple

Weekly sync of [Autodesk Platform Services](https://aps.autodesk.com/developer/documentation) API documentation into an Obsidian knowledge vault, with semantic change detection.

**Install the desktop app:** [`docs/guide/install.md`](docs/guide/install.md). No Python or Git needed. The rest of this README is for developers.

License: [MIT](LICENSE). Plan and roadmap: [`docs/plan/ROADMAP.md`](docs/plan/ROADMAP.md) (index of all plan docs: [`docs/plan/README.md`](docs/plan/README.md)).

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

Defaults live under `config/` (override with env vars prefixed `APIRIPPLE_`):

| Path | Purpose |
|------|---------|
| `config/sources.yaml` | Which APS doc APIs to sync (TOC URLs, enable flags) |
| `config/settings.yaml` | Concurrency, vault paths, Neo4j, feature flags |

On first run, SQLite and data files are created under `data/` (or `APIRIPPLE_DATA_DIR`). The Obsidian vault defaults to `./vault` (or `APIRIPPLE_VAULT_DIR`). Tool-owned dirs get a `.apiripple-owned` marker automatically when sync runs.

Check sources reach the CDN:

```bash
apiripple doctor
```

### 3. Build the dashboard (required)

The web UI is **not** committed to git. Build it once before `serve`:

```bash
cd web
npm ci
npm run build
cd ..
```

Output goes to `source/apiripple/web/static/` (gitignored). If you skip this step, `apiripple serve` still starts the API but shows a “bundle missing” page.

### 4. Run the dashboard

```bash
apiripple serve
```

Open **http://127.0.0.1:8765**.

### UI development (hot reload)

Run the API and Vite dev server together so you do not need `npm run build` after every change:

```powershell
$env:APIRIPPLE_DISABLE_API_AUTH = "1"
apiripple serve
```

In a second terminal:

```bash
cd web
npm run dev
```

Open **http://127.0.0.1:5173** (API calls proxy to `:8765`).

Preview a sync without writing the vault:

```bash
apiripple run --plan --source oauth_v2
```

When API auth is on (a token is set, or the server binds beyond loopback), the console prints an API token. The browser never receives it: the first visit shows a sign-in page where you paste the token, and the server answers with an HttpOnly, SameSite=Strict session cookie. Scripts and the CLI send the token in the `X-APIRipple-Token` header (or `Authorization: Bearer`). Tokens in URLs are no longer accepted.

For local dev only (no token):

```powershell
$env:APIRIPPLE_DISABLE_API_AUTH = "1"
apiripple serve
```

Bind on all interfaces (e.g. LAN testing):

```bash
apiripple serve --host 0.0.0.0
```

### 5. First sync (optional but recommended)

Sync one API first (faster smoke test):

```bash
apiripple run --source oauth_v2
```

Full sync of all enabled sources:

```bash
apiripple run
```

Progress and cancel: dashboard **Activity** / job tray, or `POST /api/jobs` with `{ "kind": "sync" }`.

After at least two runs, **Changes** and diffs populate. Open **Vault** in the UI to browse notes.

### 6. Optional: Neo4j + graph explorer

Graph features use SQLite by default. For NVL + Cypher against Neo4j:

1. Set `APIRIPPLE_NEO4J_PASSWORD` (and optionally `feature_neo4j: true` in `config/settings.yaml`).
2. Start Neo4j: `docker compose --env-file docker/.env -f docker/docker-compose.yml --profile graph up -d neo4j`
3. `apiripple graph rebuild`
4. `apiripple graph push-neo4j`

Disable graph plugin entirely: `APIRIPPLE_FEATURE_GRAPH=0` or `feature_graph: false` in settings (Links view still works).

### 7. Verify

```bash
pytest tests/ -q
cd web && npm run typecheck && npm test
```

### Troubleshooting

| Issue | What to do |
|-------|------------|
| Dashboard 503 / “bundle missing” | `cd web && npm ci && npm run build` |
| 401 on API | Copy token from `serve` output or set `APIRIPPLE_DISABLE_API_AUTH=1` |
| Empty vault after sync | Run `apiripple doctor`; check enabled sources; inspect job logs in UI |
| Neo4j / Cypher 503 | Start compose Neo4j service; set password env; enable `feature_neo4j` |

---

## Quick CLI reference

```bash
apiripple doctor          # validate configured sources
apiripple discover        # count pages per source
apiripple run             # full sync pipeline
apiripple reparse         # re-render from stored HTML (offline)
apiripple graph rebuild   # SQLite knowledge graph
apiripple serve           # API + dashboard on :8765
```

## Docker deploy (full stack backend)

Docker runs the **same Python backend and baked web UI** as the Tauri desktop sidecar: API, dashboard, vault browser, jobs, and the in-process scheduler. The Tauri shell (tray, single-instance, OS notifications) is **not** in the container — use a [desktop installer](#distribution) for that, or open http://127.0.0.1:8765 in a browser.

### 1. Configure

```bash
cp docker/.env.example docker/.env
```

Edit `docker/.env`:

| Variable | Required | Purpose |
|----------|----------|---------|
| `APIRIPPLE_API_TOKEN` | yes | API auth (compose binds the dashboard on loopback, but the process listens on `0.0.0.0` inside the container) |
| `APIRIPPLE_NEO4J_PASSWORD` | yes (always set; enforced when Neo4j starts) | Neo4j credentials |
| `COMPOSE_PROFILES=graph` | for graph/Cypher | Starts Neo4j alongside `apiripple` |
| `APIRIPPLE_FEATURE_NEO4J=1` | with `graph` profile | Enables Neo4j-backed graph explorer and Cypher |

### 2. Build and run

**Core** (API + dashboard + scheduler):

```bash
docker compose --env-file docker/.env -f docker/docker-compose.yml up -d --build
```

**Full stack** (+ Neo4j graph mirror):

```bash
# Option A: set COMPOSE_PROFILES=graph and APIRIPPLE_FEATURE_NEO4J=1 in docker/.env, then:
docker compose --env-file docker/.env -f docker/docker-compose.yml up -d --build

# Option B (Windows, from repo root):
just docker-full
```

Open **http://127.0.0.1:8765**, sign in with the token from `docker/.env`. Neo4j Browser (full stack only): **http://127.0.0.1:7474**.

The image **builds the web UI** in a Node stage; you do not need a local `npm run build` for Docker.

### 3. Volumes and Obsidian

| Volume | Contents |
|--------|----------|
| `tas-data` | SQLite, job state, raw HTML |
| `tas-vault` | Obsidian vault (inside Docker Desktop’s VM — not visible to host Obsidian by default) |
| `tas-config` | `settings.yaml`, `sources.yaml` (seeded on first start if missing) |
| `neo4j-data` | Graph DB (full stack only) |

To edit the vault in **host Obsidian**, bind-mount a host folder: set `APIRIPPLE_VAULT_HOST_DIR` in `docker/.env` and uncomment the vault bind line in `docker/docker-compose.yml`.

After the first sync, publish the graph: dashboard **Graph** → *Publish to Neo4j* (or `apiripple graph push-neo4j` via `docker compose exec`).

### 4. Operations

```bash
docker compose --env-file docker/.env -f docker/docker-compose.yml logs -f apiripple
docker compose --env-file docker/.env -f docker/docker-compose.yml --profile graph down
curl -fsS http://127.0.0.1:8765/healthz
```

Corporate SSL / offline PyPI: [docker/certs/README.md](docker/certs/README.md) and `docker/prepare-wheelhouse.ps1`.

| Service | Profile | Role |
|---------|---------|------|
| `apiripple` | (default) | API, dashboard, **only scheduler** (no cron sidecar) |
| `neo4j` | `graph` | Graph mirror for NVL + Cypher (Neo4j 5 Enterprise — licence accepted in compose) |

A fresh `tas-data` volume seeds the global schedule to Sundays 03:00 UTC. Change it in the app, or per domain/source. `APIRIPPLE_SCHEDULE_CRON` only applies when no schedule exists yet.

On a native desktop (non-Docker), `apiripple schedule install` keeps `apiripple serve --headless` running at login; `apiripple schedule uninstall --legacy` removes units from the old installer.

## Visual Studio

Open **`apiripple.sln`** (Python development workload) or use **File → Open → Folder** on the repo root. The solution loads `apiripple.pyproj` (package + tests, startup `source\apiripple\cli.py` with `serve` and `APIRIPPLE_DISABLE_API_AUTH=1`). Project **Python** menu commands: **pip install -e .[dev]** and **web: npm ci && build**.

Committed profiles:

| File | Purpose |
|------|---------|
| `launch.vs.json` | F5 debug targets (`apiripple serve`, `doctor`, plan sync) |
| `tasks.vs.json` | Build / Rebuild tasks (editable Python install, `web` npm build) |

1. Run **Build → Full dev build (Python + dashboard)** once (or the individual build tasks).
2. In the debug dropdown, choose **apiripple serve (API + dashboard)** and press F5.
3. Set the Python environment to `.venv\Scripts\python.exe` if the default interpreter is wrong (**View → Other Windows → Python Environments**).

`APIRIPPLE_DISABLE_API_AUTH=1` is set on the serve profile so the dashboard works without copying the API token. For UI hot reload, start **Run Web: npm run dev (Vite)** from a file’s context menu while the API is running, then open http://127.0.0.1:5173.

## Distribution

| Channel | How |
|---------|-----|
| Desktop (Tauri) | `python packaging/build.py --flavor window` after `pip install -e ".[packaging]"` and Rust/Tauri deps. Launch the **desktop installer / `APIRipple.exe`**, not `resources/backend/apiripple.exe`. Release builds use a GUI shell (no extra terminal). Debug builds (`cargo tauri dev`) may show a console for Rust logging. |
| Browser bundle | `python packaging/build.py --flavor browser` → zip/tar under `dist/` |
| Native server | `apiripple schedule install` or `apiripple schedule install --system` |
| Docker | `cp docker/.env.example docker/.env`, `docker compose --env-file docker/.env -f docker/docker-compose.yml up -d --build` (full stack: `COMPOSE_PROFILES=graph` in `.env` or `just docker-full`) |
| Python CLI | `pip install -e .` or `uv tool install` from a wheel that includes the built UI |

Spec: [`docs/plan/v5/40-distribution.md`](docs/plan/v5/40-distribution.md). Debug: `.vscode/launch.json` (web + desktop profiles) and `just dev` / `just desktop-dev`.

Unsigned desktop builds: Windows SmartScreen → More info → Run anyway; macOS right-click → Open, or `xattr -dr com.apple.quarantine /Applications/APIRipple.app`.

Corporate desktop builds: install Rust via rustup, set `CARGO_HTTP_CAINFO` to a PEM bundle (see `docker/export-corporate-ca.ps1`), and use an internal crates mirror or `cargo vendor` when crates.io is blocked.

### Desktop logs (support)

- Rotating file: `%LOCALAPPDATA%\\apiripple\\data\\logs\\apiripple.log` on Windows (see **Settings → health** for the resolved path).
- In the dashboard: **Logs** in the top bar or **Help → Open diagnostics log** (**Ctrl+Shift+J**). The drawer tails live server output; it is aimed at troubleshooting, not everyday use.
- Tauri also writes sidecar stderr to its app log directory as `sidecar-stderr.log`.

## Frontend development

After UI changes:

```bash
cd web && npm install && npm run build
```

Restart `apiripple serve` to pick up new static assets.

Feature flags: `feature_graph` / `feature_neo4j` in `config/settings.yaml`, or `APIRIPPLE_FEATURE_GRAPH` / `APIRIPPLE_FEATURE_NEO4J`.

CI: `.github/workflows/ci.yml` (pytest, ruff, web build, OpenAPI drift, Docker).

<!-- legacy-brand -->
## Upgrading from tas-sync

The project was renamed to APIRipple. The `tas-sync` command, the `TAS_*` environment variables, the `X-TAS-API-Token` header and the `tas_sync` Python package still work through 1.x and print a deprecation notice. Existing vaults are read as they are, and existing notes are not rewritten just to change their markers. To move the default workspace folder, run `apiripple workspace migrate` (a dry run), then `apiripple workspace migrate --apply`. The original folder is kept next to the new one. <!-- legacy-brand -->
