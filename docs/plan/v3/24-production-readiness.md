# 24 — Production readiness: security, packaging, contract, operations, quality gates

Status: **proposed** · Inputs: [findings/security.md](findings/security.md), [findings/platform.md](findings/platform.md), [findings/quality-ops.md](findings/quality-ops.md).
Target for "production ready" (decision D-1): **a single user can install tas-sync in minutes on Windows, macOS or Linux, leave it running for months, and trust it.** It must be safe while a browser is open, honest about failures, recoverable after crashes, and upgradeable without losing data. Docker supports always-on and LAN use. Team-server mode is designed for, not built.

## 1. Secure by default

### 1.1 Request guard (always on)

The guard runs for every `/api`, `/mcp` and `/feeds` request **whether or not auth is enabled**. This fixes SEC-1, PLAT-3, and part of PLAT-1 and PLAT-2.

1. **Host allowlist:** loopback names, plus the configured bind host and `allowed_hosts`.
2. **Origin check on every non-GET request:** the Origin must equal the server's own origin, or the dev origin when `TAS_ALLOW_DEV_ORIGIN` is set. If Origin is absent, require `Sec-Fetch-Site: same-origin|none`.
3. **Content type:** mutations require `Content-Type: application/json`, which blocks HTML-form CSRF.
4. **No side-effecting GETs:** export enqueue moves to `POST`, and legacy streams are removed.

### 1.2 Authentication modes

| Mode | When | Mechanism |
|------|------|-----------|
| `local-session` (default) | Loopback bind | `serve --open` prints and opens a one-time launch URL `http://127.0.0.1:8765/?launch=<nonce>`. The server swaps the nonce for an **HttpOnly, SameSite=Strict** session cookie. No token goes in localStorage, SSE URLs or logs (SEC-5, FE-13). `/api/system/session` hands out nothing. |
| `token` | CLI, MCP, scripts, Docker | `Authorization: Bearer` with a token from env or the OS keyring. **Required** for any non-loopback bind: `serve --host 0.0.0.0` refuses to start without one (PLAT-1). Auth is derived from the **actual** bind, not from settings. |
| `oidc` | Team server (later) | `AuthProvider` interface reserved. Not implemented in this plan. |

`TAS_DISABLE_API_AUTH` stays dev-only. It is ignored unless the bind is loopback **and** `TAS_DEV=1`, and the UI shows a red "auth disabled" badge.

### 1.3 Dangerous settings are not API-writable

`data_dir`, `vault_dir`, `config_dir`, `ui_bind_host`, `allowed_hosts`, `neo4j_uri`, AI provider allowlists and source base URLs are **config-file only, applied on restart** (SEC-2, PLAT-10). The API returns them read-only, with `source: file|env|default` provenance (PLAT-4). `TAS_DISABLE_PATH_CHECKS` is not honoured by `serve`.

### 1.4 Outbound fetch policy (SSRF)

Each source adapter declares allowed hosts (SEC-4, [21 §6](21-target-architecture.md#6-sources-the-sourceadapter-contract)).

- `follow_redirects` re-checks each hop against the allowlist.
- Private, loopback and link-local IP ranges are blocked after DNS resolution unless the source opts in.
- Response size cap.
- URL resolve only accepts hosts some adapter claims.

### 1.5 Vault write policy

- Canonicalise paths (NFC, strip trailing dots and spaces, reject `:` ADS, reserved device names, `..`, absolute and UNC paths).
- Allow `.md` only through the generic file API.
- Deny dot-folders (`.obsidian/`, `.git/`, `.trash/` except through the trash endpoints).
- Owner rules come from the manifest **after adoption** (VAULT-1, VAULT-9, VAULT-10, SEC-3).
- Trash restore is constrained to `.trash/` keys.

### 1.6 Browser hardening

- Middleware adds CSP (`default-src 'self'`; no inline script; the theme first-paint script moves to a hashed or external file), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin` and a restrictive `Permissions-Policy` (SEC-8).
- Markdown preview keeps DOMPurify. Add a test corpus of hostile notes: `javascript:` links, SVG, raw HTML, mermaid if re-added.

### 1.7 Graph and Cypher

- Neo4j is optional and on Community edition by default. Compose binds it to loopback, requires a password (no `changeme`) and disables APOC file I/O.
- Cypher console:
  - a lexical allowlist (no `LOAD CSV`, `CALL dbms.*`/`apoc.*` writes, `PERIODIC COMMIT`);
  - a real transaction timeout;
  - a least-privilege read-only user;
  - typed result conversion;
  - fast failure when Neo4j is down (SEC-7, GRAPH-3, GRAPH-4, GRAPH-11).
- `/neighborhood` depth is capped at 2, with hub suppression (GRAPH-12).

### 1.8 Secrets

- Secrets live in env or the OS keyring (`keyring` lib): API token, GitHub token, Neo4j password, AI keys, notification channel URLs.
- They are never written to `settings.yaml`, never echoed by the API (masking already works — keep it), and redacted in logs and diagnostics bundles.
- `.env-example` documents every variable. `doctor --env` reports unparseable lines (the repo `.env` currently has one, OPS-19) and settings that are shadowed by env.

### 1.9 Per deployment mode

| Mode | Must-have before calling it supported |
|------|----------------------------------------|
| Local loopback | §1.1 guard, local-session auth, restart-only dangerous settings, CSP, vault write policy |
| Docker / LAN | All of the above, plus a required token, loopback-published ports by default (LAN opt-in via an explicit `TAS_PUBLIC_HOST`), TLS via reverse proxy recipe, no token handout, Neo4j profile opt-in |
| Team server (future) | OIDC provider, per-user audit log, roles (viewer/editor/admin), Postgres implementation of the `Database` interface — design only |

## 2. Install, workspace and upgrade

### 2.1 Install paths

| Audience | Path | Notes |
|----------|------|-------|
| Most users | `uv tool install tas-sync` (or `pipx install tas-sync`) | The wheel **includes the built UI**: CI builds `web/` and packages `static/`. The repo never tracks build output (OPS-6). |
| Windows non-developers | Optional single `.exe` launcher (PyApp) | Stretch. Wraps the same wheel and adds a Start-menu shortcut. |
| Always-on / LAN | `docker compose up -d` | Redesigned compose (§2.4) |
| Contributors | `just setup` (or `nox`) | One command: venv, editable install, `npm ci`, pre-commit (OPS-21) |

### 2.2 First run (`tas-sync init`)

An interactive wizard, also available as the UI first-run flow ([22](22-ux-spec.md)):

1. Choose the workspace (default from `platformdirs`) and the vault folder. It detects an existing Obsidian vault (`.obsidian/`) and warns when the vault path would push notes over the Windows path limit.
2. Pick APIs from the catalogue. The catalogue is discovered from the CDN or the official APS routing table, not hand-maintained. Defaults are small.
3. Choose a schedule (weekly by default), and optionally `schedule install` for headless OS-level runs.
4. Optional extras: notifications, agents (MCP), graph.
5. Run `doctor`: CDN reachability, corporate proxy and certificates, disk space, long-path support on Windows.
6. Start the first sync with live progress, then open the vault.

Package defaults (default sources, vault templates, migrations) ship as package data (OPS-5, PLAT-11). `config/settings.yaml` in the repo is replaced by `settings.example.yaml`, and personal paths are never committed again (OPS-9).

### 2.3 Upgrades and data safety

- Startup migrations are transactional. An automatic `data/backups/state-<version>-<ts>.db` copy is taken before any schema change. A newer schema than the code knows ⇒ refuse to start with a clear message (PLAT-13).
- `tas-sync backup` / `tas-sync restore` cover the DB, config and (optionally) a vault zip.
- A parser/render version bump triggers the reparse job and the "format update" notice ([21 §5.2](21-target-architecture.md#52-parser--and-render-version-re-derivation)).
- `tas-sync migrate v3` runs the one-time repair and adoption ([21 §5.3](21-target-architecture.md#53-vault-adoption)) with `--dry-run` first.

### 2.4 Docker topology

The current compose file splits config across containers, runs two schedulers and hides the vault in a named volume. The new topology (OPS-7, OPS-8, OPS-14, PLAT-18, GRAPH-11):

```yaml
services:
  tas-sync:              # one service: API + UI + in-app scheduler + worker
    image: ghcr.io/<org>/tas-sync:<version>
    ports: ["127.0.0.1:8765:8765"]     # LAN only by explicit override
    environment: [TAS_API_TOKEN (required), TAS_PUBLIC_HOST?]
    volumes:
      - ./workspace:/workspace          # config + data (bind mount: visible, backed up)
      - ${VAULT_DIR}:/workspace/vault   # host folder Obsidian can open
    healthcheck: GET /api/v1/healthz    # cheap liveness, no CDN calls
    stop_grace_period: 60s              # cancel + drain the running job
  neo4j:                 # profiles: [graph] — Community image, loopback, required password
```

Image work: `.dockerignore`, a narrow `COPY`, pinned base digests, a supercronic checksum (or remove supercronic, since there is one scheduler), multi-arch, an SBOM, a trivy scan, and no default `--trusted-host`.

## 3. API contract

- **Versioning:** move to `/api/v1`, keeping old paths as deprecated aliases for one release.
- **Response models:** a Pydantic response model on every operation. Status, severity, event, kind and outcome are enums shared from `domain/`. This fixes stored `add` vs `additive` and `completed` vs `success` (PLAT-7, PLAT-8).
- **Errors:** one envelope: RFC 9457 `application/problem+json` with `type`, `title`, `status`, `detail`, `code` (e.g. `job_active`, `neo4j_unavailable`), and `errors[]` for validation.
- **Pagination:** cursor-based (`?cursor=&limit=` → `next_cursor`) everywhere lists can grow (changes, jobs, runs, search, vault tree children).
- **Codegen:** `openapi-typescript` + `openapi-fetch`. The generated client is committed, and CI fails if regenerating changes it. Plugin routes are registered at app construction so they appear in the spec (FE-7, OPS-10).
- **Contract tests:** schemathesis runs against the sandbox server in CI (INV-10).

## 4. Observability

- **Logging:**
  - stdlib `logging` with JSON lines to `<workspace>/logs/tas-sync.log` (rotating), and human-readable lines on the console.
  - Context vars carry `request_id`, `job_id` and `run_id`.
  - WARNING and above from any job is mirrored into `job_logs`, so "See job logs for details" is never empty again (PLAT-9).
  - Tracebacks go to the log file, never to API clients.
- **Health:**
  - `GET /api/v1/healthz`: process up.
  - `GET /api/v1/readyz`: DB writable, migrations current, worker alive, scheduler alive.
  - `GET /api/v1/system/status`: last successful sync per source, next scheduled run, staleness, disk usage, pending format update.
  - The Neo4j status check is cached and bounded (PLAT-14, PLAT-18).
- **Staleness alarm:** if no successful sync has happened in 1.5× the schedule interval, raise an in-app alert and notification. This catches the silent-schedule failure class (PLAT-5).
- **Diagnostics bundle:** Settings → About → "Copy diagnostics" produces a redacted zip with versions, settings provenance, last 500 log lines, last 10 runs and the DB size report. It's for bug reports.
- **Swallowed errors are bugs:** a ruff rule (`BLE001`) is enforced, and every `except Exception` must log with `exc_info` and set a typed outcome (GRAPH-2).

## 5. Reliability

| Concern | Requirement |
|---------|-------------|
| Partial failure | Per-source outcomes; one failing TOC ⇒ that source `failed`, run `partial`, others proceed (INV-7) |
| Concurrency | DB queue with resource locks and atomic leases ([21 §12](21-target-architecture.md#12-jobs-scheduling-and-locking)); CLI uses the same queue when a server is running (PLAT-17) |
| Scheduling | Persisted `last_fired_at`, catch-up with grace, enqueue when busy, timezone-aware, scoped schedules, OS-level schedule option |
| Shutdown | Cancel the running job cooperatively, drain within the grace period, release the lock, mark it `interrupted` if killed (PLAT-12) |
| Crash mid-apply | Per-file atomic writes; manifest updated per file; resumable apply (re-plan is idempotent) |
| Disk | Pre-flight free-space check; retention and compaction; DB size report |
| Windows | Long-path detection and the deterministic shortening policy; LF everywhere; no reliance on case-sensitive paths |
| Inputs | Validate job params and scopes (422); numeric settings constrained (`max_concurrency ≥ 1`, `0 < success_threshold ≤ 1`) (PLAT-10) |

## 6. Quality gates (definition of done)

This responds to RC-3 and the 2026-10-14 lesson.

### 6.1 CI pipeline (required checks on every PR and every branch push)

| Job | What | Fails when |
|-----|------|-----------|
| lint | ruff (pinned version and config in `pyproject.toml`), ruff format, `tsc`, eslint (new) | Any error (OPS-2) |
| unit | pytest (sandbox fixture, sockets blocked), vitest | Any failure; coverage below ratchet |
| golden | Golden vault scenarios: two-run idempotency, scoped sync, adoption, protected regions, archive, digests, index notes | Any diff vs `tests/golden/` without a reviewed `--update-golden` |
| contract | Export OpenAPI + regenerate the TS client (must be unchanged); schemathesis against the sandbox server | Drift or schema violation |
| e2e | Playwright against a **seeded fixture server it starts itself** (never `:8765`) | Any console error, any unexpected 4xx/5xx, any axe violation (serious/critical), screenshot diff above threshold, journey failure |
| budgets | Bundle size (entry ≤ 150 KB gzip, any route ≤ 400 KB gzip), API p95 on the fixture DB | Over budget (FE-4) |
| security | `pip-audit`, `npm audit --omit=dev` (high+), licence allowlist, secret scan | New high/critical finding |
| package | Build the wheel with the UI; install into a clean venv; `tas-sync --version`, `serve` smoke; Docker build + trivy | Any failure (OPS-5, OPS-6) |
| matrix | ubuntu + **windows**; Python 3.11 and 3.13 | Any leg fails (OPS-20) |
| nightly | Live canary: scoped sync of a small API against the real CDN; drift report | Parser drift or failure (opens an issue) |

### 6.2 Test safety rules (OPS-3, OPS-4, VAULT-25, FE-9)

- One autouse `workspace` fixture creates a temp workspace and sets **every** path. It disables dotenv loading (`Settings(_env_file=None)`) and clears every cached settings function, including module-level imports in routers. Routers take settings via dependency injection, not module imports.
- `TAS_DISABLE_PATH_CHECKS` is removed from the global conftest. Tests that need it opt in locally.
- `pytest-socket` blocks network. Fetch, SDK and AI clients use injected transports.
- E2E `playwright.config.ts` starts its own server on a random port with a seeded fixture workspace and **refuses** a `baseURL` pointing at port 8765.

### 6.3 Definition of done (applies to every roadmap item)

1. The item's *Verify* check exists as an automated test and passes in CI. The PR links the run.
2. Real-output inspection where relevant: golden vault diff reviewed; screenshot reviewed for UI work.
3. Docs updated (user guide or config reference) when behaviour or settings change.
4. `docs/tasks/todo.md` box ticked **with the CI link**. No link, no tick.

## 7. Repository hygiene and releases

- `git rm --cached` `build/`, `.vs/`, `obj/`, `tmp_dbg_sync*/`, `source/tas_sync.egg-info/`, `web/test-results/`, `source/tas_sync/web/static/index.html`. Anchor every ignore rule (`/data/`, `/staging/`, `/dist/`). A CI hygiene check fails if ignored or untracked-by-policy paths are committed (OPS-17, lesson 2026-10-19).
- `.gitattributes`: `* text=auto eol=lf` (vault output is LF regardless: VAULT-4).
- The theme first-paint script becomes a Vite `transformIndexHtml` plugin, so builds leave the tree clean (OPS-13).
- **Versioning:** a single version source (`tas_sync.__version__`, which the web `package.json` reads at build). Tags `vX.Y.Z`, Release Please for the CHANGELOG, wheel to an internal index or GitHub releases, image to GHCR.
- **Governance files:**
  - `SECURITY.md`, `CONTRIBUTING.md`, `CODEOWNERS`.
  - A `LICENSE` and distribution terms for the vendored `@adsk/weave-shadcn` tarball and fonts, **to be confirmed with the owning teams** before any distribution beyond the current users (OPS-18).

## 8. Documentation IA

| Doc | Audience | Notes |
|-----|----------|-------|
| `README.md` | Everyone | What it is, 3-step install, screenshot, links. Remove the stale claims (OPS-19). |
| `docs/user-guide/` | Users | First run, sources and URLs, vault and editing rules, changes and diffs, notifications, agents (MCP), FAQ |
| `docs/admin/` | Operators | Docker, LAN and TLS, backups, upgrades, corporate proxy and certificates, security model |
| `docs/reference/config.md` | Both | **Generated** from the settings model (types, defaults, env names, restart-required) |
| `docs/reference/api.md` | Integrators | Generated from OpenAPI; MCP tool reference |
| `docs/architecture/` | Contributors | Updated architecture from [21](21-target-architecture.md) and ADRs (one per decision D-1…D-3, adapters, sinks) |
| `docs/plan/` | Planning | v1/v2 docs get an "archived — superseded by v3" banner; v2 status lines corrected |

## 9. Developer experience

- `justfile` (or `noxfile.py`) with `setup`, `dev` (API + Vite), `test`, `e2e`, `lint`, `build`, `package`.
- pre-commit: ruff, ruff format, eslint, prettier, a hygiene check, a secret scan.
- A devcontainer for a reproducible Linux environment. The Windows-native path stays first-class (the primary developer uses Windows).
- `tas-sync doctor --env` explains the effective settings and their sources.
- The Visual Studio solution files stay, but move to `tools/vs/` and are documented as optional.
