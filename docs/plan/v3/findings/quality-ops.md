# Findings — Quality, CI, packaging, Docker, DX & docs

> Source: v3 audit, 2026-10-21, commit a7645a7 (branch feat/graph-update); file:line refer to that commit.

## Summary

23 findings: 1 Critical, 11 High, 9 Medium, 2 Low.

- **CI has almost certainly never run, and 2 of its 4 jobs would fail.** It triggers only on `main`/`master`, which hasn't moved since before `ci.yml` existed. Unpinned ruff reports 99 errors, and the committed `openapi.json` lacks 4 live paths.
- **Tests aren't isolated or hermetic.** Env and `.env` override the per-test YAML, so tests can write into a real vault. They also make live GitHub calls with the developer's token.
- **Packaging only works from a source checkout.** Docker vaults silently lack `_Dashboards/` and `_Meta/`.
- **A clean clone serves a blank dashboard.** A tracked, stale `index.html` references 11 untracked assets.
- **The compose deployment is unsafe and doesn't deliver a usable vault.** The API token is retrievable from the LAN, and the healthcheck makes ~75k CDN requests/day.
- **The typed API contract is nominal.** 0 of 56 operations declare a response model.
- **Several checklist items marked done are not done.** These include the axe gate, the generated client, untracking `static/` and egg-info, and B-L1/2/3/5.

## Test & lint results

pytest ran fully sandboxed: all `TAS_*_DIR` pointed at an isolated sandbox, Neo4j at a dead port, an empty GitHub token and a dead proxy. Not run: Docker build, pip-audit, coverage, Playwright.

| Check | Result |
|---|---|
| `pytest` (sandboxed, offline) | **73 collected · 67 passed · 6 failed · 54.9 s**. On the dev env: 72 passed / 1 failed |
| The 6 failures, re-run without the `TAS_VAULT_DIR` override | 5 vault tests pass: the env override had redirected them (OPS-3). `test_web_api.py::test_config_schema_and_yaml_roundtrip` still fails with `assert 8 == 6`, because `.env` `TAS_MAX_CONCURRENCY` outranks the YAML |
| Slowest | `test_golden_corpus_second_run_304_stable` 12.5 s, `test_sync_twice_all_304…` 9.8 s, `test_golden_corpus_vault_output` 7.5 s, `test_subtree_scope…` 4.8 s, `test_graph_routes_when_enabled` 3.1 s |
| Warnings | 7× `python-dotenv could not parse statement starting at line 31`. Un-awaited `EventBus.publish` (`test_job_logs_and_phases`). `StarletteDeprecationWarning`. 1× `ResourceWarning: unclosed database` |
| SDK stage in golden tests | DB records `sdk_digest: [WinError 10061] … refused` while the run status is `success`. The real network call was blocked by the dead proxy |
| `ruff check source tests` | **99 errors** (68 in `source/`), 77 auto-fixable. Top codes: I001 31, F401 17, UP017 7, UP035 6, PIE810 6, SIM102 5. Same result with `--isolated` (ruff 0.17 defaults) |
| `ruff format --check` | **68 files** would be reformatted, 45 OK |
| `npm run typecheck` | ✅ exit 0, 18 s |
| `vitest run` | ✅ 15 files / 35 tests, 24.5 s |
| `npm audit --omit=dev` | 7 vulnerabilities, none high or critical: react-router(-dom) moderate ×2 (open redirect, fix needs v7.18+), @tiptap/core and starter-kit moderate via @adsk/weave-shadcn (no fix), katex low via mermaid |
| OpenAPI drift | Live spec: 44 paths. Committed spec: 40. Missing: `/api/vault/backlinks`, `/api/vault/folder`, `/api/vault/resolve`, `/api/vault/trash/restore` |
| Tracked junk | ~8.5 MB (OPS-17) |

## Index

Effort: S ≤½d, M 1–2d, L 3–5d, XL >5d. Verified = evidence re-read against the repo at a7645a7 (Critical/High only).

| ID | Severity | Title | Effort | Verified |
|---|---|---|---|---|
| OPS-1 | Critical | Compose exposes a fully controllable API (and Neo4j) to the network | M | ✓ static; PoC not re-run |
| OPS-2 | High | CI has never run on R0–R9 and is red by construction | S | ✓ |
| OPS-3 | High | Test suites can mutate a developer's real vault | M | ✓ |
| OPS-4 | High | Non-hermetic tests: repo `.env`, live GitHub/npm calls | M | ✓ |
| OPS-5 | High | Non-editable installs broken; Docker vaults lack dashboards (B-H3) | M | ✓ |
| OPS-6 | High | Clean clone serves a blank dashboard | S | ✓ |
| OPS-7 | High | Compose topology: hidden vault, split config, two schedulers | M | ✓ |
| OPS-8 | High | Healthcheck hammers Autodesk's CDN (~75k req/day) | S | ✓ |
| OPS-9 | High | Committed personal config masquerades as product defaults | S | ✓ |
| OPS-10 | High | Typed API contract is nominal; drift check guards little | L | ✓ |
| OPS-11 | High | E2E/a11y gates weaker than the definition of done | M | ✓ |
| OPS-12 | High | Risky backend paths have no tests | L | ✓ |
| OPS-13 | Medium | Non-idempotent build mutates tracked `web/index.html` | S | — |
| OPS-14 | Medium | Dockerfile reproducibility and supply chain | M | — |
| OPS-15 | Medium | Dependency hygiene: unused deps, core ≠ extras, no lock | M | — |
| OPS-16 | Medium | PageRank silently disabled (missing scipy) | S | — |
| OPS-17 | Medium | ~8.5 MB tracked junk and ignore traps | S | — |
| OPS-18 | Medium | No release engineering or governance files | M | — |
| OPS-19 | Medium | Docs drift and false "done" claims | M | — |
| OPS-20 | Medium | CI design gaps beyond "it doesn't run" | M | — |
| OPS-21 | Medium | DX friction and Windows quirks | M | — |
| OPS-22 | Low | Test-suite code quality | M | — |
| OPS-23 | Low | Ops leftovers from the v1 audit | S | — |

## Critical and High

### OPS-1 [Critical] Docker compose exposes a fully controllable API (and Neo4j) to the network

**Evidence**
- The dashboard service:
  - runs `serve --host 0.0.0.0` with `TAS_UI_BIND_HOST: 0.0.0.0`
  - publishes `"8765:8765"` on all interfaces
  - sets no `TAS_API_TOKEN` (`docker/docker-compose.yml:41,47,51-52`)
- The guard exempts `/api/system/session` (`web/security.py:97`). That endpoint returns the token (`web/routers/system_router.py:45-51`).
- The allowed Host set is {localhost, 127.0.0.1, ::1, bind_host} (`security.py:41-53`). Non-GET requests pass when Origin is absent or localhost (`security.py:55-64,94`).
- In-process PoC under the compose env:
  1. `GET /api/config` with `Host: 192.168.1.50` → 403.
  2. `GET /api/system/session` with `Host: localhost` → 200, 43-char token.
  3. `GET /api/config` with that token → 200.
  4. `POST /api/vault/folder` with the token and no Origin → 200, folder created.
- Neo4j (`docker-compose.yml:3-10`):
  - image `neo4j:5-enterprise` with `NEO4J_ACCEPT_LICENSE_AGREEMENT: "yes"`
  - `NEO4J_AUTH: neo4j/${TAS_NEO4J_PASSWORD:-changeme}`
  - `NEO4J_PLUGINS: '["apoc"]'`
  - ports 7474/7687 on all interfaces

  The code uses no APOC and no Enterprise-only feature.
- Verified ✓ (`docker-compose.yml:3-10,41,47,51-52`; `security.py:41-64,94,97`; `system_router.py:45-51`; `git grep -i apoc source` → 0). The PoC was not re-run because no server was started.

**Impact**
- Anyone on the LAN can read, write and delete vault files, change config (including paths) and run jobs.
- Legitimate remote users still get 403, so the exposure adds risk with no benefit.
- Neo4j is reachable with a default password and APOC file/HTTP procedures.
- The licence-acceptance variable is set on the user's behalf. The appropriate internal owners must confirm the licensing and distribution terms; this is a technical observation, not a legal interpretation.

**Root cause:** An unauthenticated endpoint hands out the token, protected only by a spoofable Host header. The compose defaults favour reachability.

**Fix**
1. Publish `127.0.0.1:8765:8765` and `127.0.0.1:7687:7687` by default. Drop port 7474 or make it opt-in.
2. Never serve the token over HTTP on a non-loopback bind.
   - Require `TAS_API_TOKEN` and fail fast at startup when it is missing.
   - Users paste the token into the UI once (stored in localStorage), or use a one-time login link printed to the logs.
3. Neo4j:
   - use the Community image
   - require a password, with no default
   - drop APOC
   - move it under `profiles: [graph]`
4. Cross-ref SEC: DNS-rebinding exposure on the default loopback bind, where `auth_disabled()` skips Host checks (`security.py:88`).

**Verify**
- TestClient tests cover spoofed Host and session behaviour per bind mode.
- A `docker compose config` test asserts loopback port bindings.
- `curl -H "Host: localhost" http://<lan-ip>:8765/api/system/session` → 401/404.

### OPS-2 [High] CI has never run on R0–R9 and is red by construction

**Evidence**
- CI triggers only on `push: branches: [main, master]` and `pull_request` (`ci.yml:3-6`).
- History:
  - The only merges are `ca44a28` (PR #1) and `de74852`, and `ca44a28..origin/main` = 0 commits.
  - `ci.yml` was added later, in `fb0b8f3` (2026-10-14).
  - `origin/main..HEAD` = 36 commits.
- The lint step `pip install ruff && ruff check source tests` (`ci.yml:19`) is unpinned. It reports 99 errors, so pytest (`ci.yml:21`) never runs.
- The drift step `npm run generate:api` plus `git diff --exit-code openapi.json` (`ci.yml:42-43`) fails on the 4 missing paths.
- Verified ✓:
  - `ci.yml:3-6,19,21,42-43` match.
  - `fb0b8f3` is not an ancestor of `origin/main`. The 0/36 commit counts reproduce.
  - There is no `[tool.ruff]` in `pyproject.toml` and no `ruff.toml`.
  - The committed spec has 40 paths and none of the 4 vault paths.
  - The ruff error count was not re-run.

**Impact:** Every "green" claim since R0 was local only. Regressions merge unnoticed, and branch protection is meaningless.

**Root cause:** CI was added but never run. There is no pinned lint config and no feature-branch trigger.

**Fix**
- Trigger on all pushes and PRs, plus `workflow_dispatch` and a nightly `schedule`.
- Add `[tool.ruff]` with `target-version="py311"` and an explicit `select`. Pin `ruff==0.17.*` in the dev extra. Run `ruff check --fix` and `ruff format` once.
- Regenerate `openapi.json`. Protect `main` and require all jobs.

**Verify:** A PR shows all 4 jobs green. A deliberately unformatted file fails CI.

### OPS-3 [High] Test suites can mutate a developer's real vault

**Evidence**
- Settings precedence is env > `.env` > YAML (`config.py:99-110`). Vault tests isolate only through `vault_dir` in a temp `settings.yaml`:
  - `tests/test_vault_crud.py:30-31`
  - `tests/test_vault_api.py:34-37`
  - `tests/test_wikilink_resolve.py:37`
- `conftest.py:20` sets `TAS_DISABLE_PATH_CHECKS=1` for every test.
- Proven with `TAS_VAULT_DIR` exported to a sandbox dir:
  - `test_vault_create_rename_delete_restore` and `test_vault_create_folder` passed.
  - They wrote `Notes/Renamed.md`, `Projects/` and `.trash/1792621114801` into that dir.
  - `.env-example` offers `# TAS_VAULT_DIR=`.
- E2E:
  - The base URL defaults to `"http://127.0.0.1:8765"` (`web/playwright.config.ts:7`), and `web/e2e/README.md` says to run against a live serve on 8765.
  - `vault-crud.spec.ts:10-12` creates "E2E Note" and never deletes it. It also clicks "New note" twice, which dismisses the first prompt.
  - The real vault has no E2E artifacts today, so the risk is latent.
- Verified ✓. The cited lines match, and `.env-example:7` matches. In `test_vault_crud.py` the YAML write is at `:32`, not `:30-31`.

**Impact:** Running tests can pollute or overwrite the user's Obsidian vault. This violates the lesson that destructive filesystem operations must be scoped.

**Root cause:**
- Isolation relies on a YAML convention instead of a central fixture.
- Path safety is disabled globally.
- E2E has no sandbox server.

**Fix**
- Add an autouse session fixture in `conftest.py`:
  - set every `TAS_*_DIR` to a `tmp_path_factory` dir
  - disable the env file (`TAS_ENV_FILE` support, or a test factory with `Settings(_env_file=None)`)
  - clear the settings cache
  - drop the global `TAS_DISABLE_PATH_CHECKS` and mark the temp dirs as owned instead
- Playwright:
  - add a `webServer` that runs `tas-sync serve --port 8799` with temp dirs seeded from `tests/golden/vault`
  - refuse any base URL on port 8765
  - make every spec clean up what it creates

**Verify**
- Point `TAS_VAULT_DIR`/`TAS_DATA_DIR` at a canary dir, run pytest, and assert the dir is still empty.
- Run Playwright and confirm the seed vault is unchanged (hash compare).

### OPS-4 [High] Tests are non-hermetic: repo `.env` and live GitHub/npm calls

**Evidence**
- `env_file=_repo_root() / ".env"` (`config.py:59`) applies to every `Settings()` in tests.
  - `test_config_schema_and_yaml_roundtrip` fails with `8 == 6` because `.env` sets `TAS_MAX_CONCURRENCY`.
  - `monkeypatch.delenv` can't remove a value that comes from `.env` (`tests/test_web_api.py:28-41`).
- Golden and scoped tests run the full `SyncService`.
  - Its SDK stage builds `SdkTracker(github_token=settings.github_token)` with a real `httpx.Client` (`pipeline/sync_service.py:190-197`, `sdk/tracker.py:30-31`).
  - There is no transport injection and no off switch.
- The token comes from `TAS_GITHUB_TOKEN` in `.env`.
- `monkeypatch.setattr("tas_sync.config.get_settings", …)` (`tests/helpers/golden_env.py:57`) misses the 20+ modules that import `get_settings` by name.
- Verified ✓:
  - `config.py:59`, `test_web_api.py:28-41`, `sync_service.py:191` and `tracker.py:31` match.
  - The repo `.env` defines `TAS_MAX_CONCURRENCY` and `TAS_GITHUB_TOKEN`. Only the key names were checked; no values were read out.
  - The `setattr` is at `golden_env.py:56`.

**Impact**
- The README "Verify" step fails locally.
- Results differ per machine.
- CI hits GitHub's unauthenticated rate limits.
- Tests are slow, flaky and use the developer's personal token.
- The same precedence means UI saves to `settings.yaml` are silently overridden by `.env` (cross-ref PLAT: show env-locked fields).

**Root cause:** There is no test-mode settings factory, and the network clients aren't injectable.

**Fix**
- Add test-mode settings that skip dotenv.
- Add `SdkTracker(transport=…)` and an off switch (`features.sdk_tracking` or `TAS_SDK_TRACKING=0`) for tests.
- Block sockets with `pytest-socket` or a global `respx` router.
- Pass `Settings` explicitly through `SyncService`.

**Verify**
- `pytest --disable-socket` passes.
- The suite passes with a hostile `.env` that a fixture writes into a temp repo root.

### OPS-5 [High] Non-editable installs are broken; Docker vaults silently lack dashboards (B-H3 regression)

**Evidence**
- `_repo_root()` walks up looking for `pyproject.toml` and falls back to `here.parents[2]` (`config.py:13-18`).
- The config/data/vault/staging defaults hang off `repo_root` (`config.py:112-122`).
- Dashboards come from `repo_root/vault-templates`. The copy is skipped silently when that dir is absent (`pipeline/sync_service.py:40-45,249-252`).
- Package data covers only `render/templates/*.j2`, `web/static/**` and `store/migrations/*.sql`.
- In a simulated install layout:
  - `repo_root` resolves to `…/lib/python3.13`
  - `load_sources` raises `FileNotFoundError`
  - `vault-templates` is absent
- Docker:
  - The image copies templates to `/app/vault-templates` (`Dockerfile:39`).
  - The code looks in `/usr/local/lib/python3.13/vault-templates`.
- Verified ✓ (`config.py:13-18,112-122`; `sync_service.py:40-45,248-252`; `pyproject.toml:43-44`; `Dockerfile:39`). The install simulation was not re-run.

**Impact**
- Docker vaults lack `_Dashboards/Overview|Coverage|Recent Changes` and `_Meta/Run Log.md`, with no error.
- For `pip install`/`pipx` users, no command works, and data would land inside the Python install.

**Root cause:** The code assumes a source checkout. The B-H3 fix only set `TAS_CONFIG_DIR`.

**Fix**
- Ship the defaults (`sources.yaml`, `settings.yaml`, `vault-templates/`) as package data and read them with `importlib.resources`.
- Replace the `_repo_root()` defaults with an explicit workspace (`TAS_HOME` or `platformdirs.user_data_dir("tas-sync")`). Add `tas-sync init [dir]` to create it.
- Fail loudly when templates are missing.
- Mind the OPS-17 ignore trap: the `data/` rule would hide `source/tas_sync/data/`.

**Verify:** A CI job builds the wheel, installs it into a fresh venv outside the repo and runs `tas-sync init` and a golden sync. It then asserts that `_Dashboards/*.md` exist. Add the same check to a Docker smoke test.

### OPS-6 [High] A clean clone serves a blank dashboard (tracked stale bundle defeats "bundle missing")

**Evidence**
- `.gitignore:29` ignores `source/tas_sync/web/static/`, yet 4 files under it are tracked:
  - `index.html`
  - `assets/schemas-C-3nQIT4.js`
  - `assets/weave-D40UbBX9.css`
  - `fonts/README.md`
- Every "rebuild static assets" commit (e.g. `a7645a7`, `e0ebea6`) updates `index.html`. It references 12 assets, and 11 are missing.
- `mount_spa` checks only that `index.html` exists (`web/routers/system_router.py:183`), so the "bundle missing" page that README §3 promises never appears.
- Because of `web/static/**/*` in package data, wheels and sdists ship the broken shell.
- Verified ✓ (`.gitignore:29`, 4 tracked files, `system_router.py:183`). Of the 12 referenced assets, only `weave-D40UbBX9.css` is tracked.

**Impact:** Every new developer who skips the build gets a blank page and 11 404s, with no guidance.

**Root cause:** The files were tracked before the ignore rule. R9 was marked done without `git rm --cached`.

**Fix**
- Run `git rm -r --cached source/tas_sync/web/static build/` (OPS-17).
- In `mount_spa`, check that every asset `index.html` references exists, and serve the 503 helper otherwise.
- Build the UI into the wheel in CI only.

**Verify**
- Clone into a temp dir, then run `pip install -e .` and `tas-sync serve`. `/` must return 503 with build instructions.
- A test asserts that `git ls-files source/tas_sync/web/static` is empty.

### OPS-7 [High] Compose topology defeats the product: hidden vault, split config, two schedulers

**Evidence**
- The vault is the named volume `tas-vault:/vault` (`docker-compose.yml:32,55,62`). On Docker Desktop it lives in the VM, where host Obsidian can't open it.
- Config is baked into each image (`COPY config /app/config`, `Dockerfile:37`, with `TAS_CONFIG_DIR=/app/config` in both services).
  - UI edits via `config_persist`/`save_sources` stay in the dashboard container's writable layer.
  - They are lost when the container is recreated, and the cron container never sees them.
- Two schedulers share one SQLite file:
  - supercronic runs `tas-sync run` weekly (`docker/crontab:2`)
  - APScheduler starts in the app lifespan (`web/app.py:37`)
  - The second run fails on the sync lock. Its exit code goes only to `/data/cron.log`, which is never rotated.
- Both services have `depends_on: neo4j` (`docker-compose.yml:33,56`), although Neo4j is optional.
- Verified ✓ (`docker-compose.yml:32-33,55-56,62`; `Dockerfile:37`; `crontab:2`; `app.py:37`).

**Impact**
- `docker compose up` never produces a vault that Obsidian can open.
- Sources added in the UI never get synced by the cron container.
- The Schedule page doesn't control cron.
- Neo4j Enterprise is forced on every deployment.
- The R9 exit criterion (doc 14) is unmet.

**Root cause:** The containers were designed as independent CLIs, not as one app with shared state.

**Fix**
- Run one `app` service (`tas-sync serve`) with the in-app scheduler as the only scheduler. Drop supercronic, or keep it for a headless profile that calls the API.
- Bind-mount the vault (`${TAS_VAULT_HOST_DIR:-./vault}:/vault`). Keep data on a named volume, because SQLite WAL is unreliable on host bind mounts.
- Put config on a volume seeded from package defaults (OPS-5).
- Move Neo4j to `profiles: [graph]`.

**Verify:** Run a compose smoke test in CI:
1. Add a source through the API.
2. Restart the container and confirm the source persists.
3. Confirm the scheduled run fires exactly once.
4. Confirm the vault is visible at the host path.

### OPS-8 [High] The container healthcheck hammers Autodesk's CDN (~75k requests/day)

**Evidence**
- The healthcheck is `HEALTHCHECK --interval=60s … CMD tas-sync doctor` (`Dockerfile:74-75`).
- `doctor` fetches every enabled TOC (`run.py:47-68`), and 26 sources are enabled.
- 2 services × 26 requests × 1,440 checks/day ≈ **74,880 requests/day**.
- During a CDN outage the containers go unhealthy, and `restart: unless-stopped` plus orchestrators may restart-loop them.
- Verified ✓ (`Dockerfile:74-75`; `source/tas_sync/run.py:47-68`; 26 `enabled: true` entries in `config/sources.yaml`). Both services use the same image, so both run the healthcheck.

**Impact**
- The tool's only data source may throttle or block the IP.
- Health signals are false.
- Bandwidth is wasted.

**Root cause:** A diagnostic command is reused as a liveness probe.

**Fix**
- Dashboard: switch the healthcheck to `curl -fsS http://127.0.0.1:8765/api/system/health`. First make that endpoint cheap: it calls `init_scheduler()` on every request (`system_router.py:58`).
- Cron/headless: check a heartbeat file instead.
- Keep `doctor` for manual and startup checks.

**Verify:** `docker inspect` health shows healthy, and there is no outbound CDN traffic over 10 minutes.

### OPS-9 [High] Committed personal configuration masquerades as product defaults

**Evidence**
- `config/settings.yaml:14` is `vault_dir: C:\Users\sulaims\Repos\_TAS\tas-sync\vault`. `:13` is `feature_neo4j: true`, and `:10` is `neo4j_auto_sync: true`. All three come from commit `f2a5e43`.
- Consequences:
  - Other Windows users' syncs target a path that doesn't exist on their machine.
  - On Linux CI the path is relative, so e2e writes to a directory literally named `C:\Users\sulaims\…\vault` inside the checkout.
  - New users get Neo4j-only routes enabled, and they fail.
  - The file is baked into Docker images (`Dockerfile:37`), where env overrides only `vault_dir`.
- Verified ✓ (`config/settings.yaml:10,13,14`).

**Impact:** Portability and first run break. CI and e2e test the author's config instead of the product defaults.

**Root cause:** A user-specific settings file doubles as the repo default.

**Fix**
- Commit `config/settings.example.yaml` or use package defaults (OPS-5).
- Ignore `/config/settings.yaml` and create it on first run or with `tas-sync init`.
- Product defaults: `feature_neo4j: false` and a workspace-relative vault.

**Verify:** On a clean clone on Linux and on Windows, `tas-sync doctor --env` shows the workspace vault and Neo4j disabled.

### OPS-10 [High] The typed API contract is nominal; the drift check guards almost nothing

**Evidence**
- The live `app.openapi()` has 56 operations, and none has a `$ref` response model. They break down as:
  - 39 free-form dicts
  - 6 untyped arrays
  - 6 empty schemas
  - 5 `dict[str,str]`
- `web/src/api/generated/models.ts:1` says "Hand-maintained". `generate:api` only writes `openapi.json` (`web/scripts/export-openapi.py`), so there is no codegen.
- Graph and ontology routes register during lifespan (`web/app.py:38`) and are missing from the exported spec. Only `/api/links/graph` appears.
- The committed spec is already 4 paths stale.
- Verified ✓:
  - `models.ts:1`, the export script and `app.py:38` match.
  - The committed spec has 48 operations with 0 `$ref` 200-responses, and its only graph path is `/api/links/graph`.
  - The only `response_model` in `source/` is `response_model=None` (`system_router.py:138`).

**Impact**
- The `completed` vs `success` failure class from `lessons.md` can't be caught.
- Frontend types drift silently.
- The R6 "generated client" and doc 11 §1.6 "typed seams" claims are false.

**Root cause:** Response models were never added. Codegen was deferred while the todo item was marked done.

**Fix (cross-ref PLAT/FE)**
- Add a Pydantic `response_model` to every route.
- Register plugin routers at app construction, gated by flags.
- Generate `models.ts` with `openapi-typescript` and drift-check both files.
- Run `schemathesis` against the TestClient app in CI.

**Verify:** A scripted CI check fails when any operation lacks a `$ref` schema. The `models.ts` header says "generated".

### OPS-11 [High] E2E/a11y quality gates are weaker than the declared definition of done

**Evidence**
- `routes.smoke.spec.ts:30-31` fails only on "185" or "Maximum update depth" errors, despite its title "without console errors" and the `lessons.md` rule.
- `@axe-core` has 0 references, yet `docs/tasks/todo.md:264` marks "[x] P5 — … Playwright/axe gate".
- `baseline-screenshots.spec.ts` saves PNGs but never compares them (no `toHaveScreenshot`).
- `vault-crud.spec.ts` has no delete step despite its "create and delete flow" title.
- The V0 and V1 exit gates are unchecked (`todo.md:244,253`).
- CI uploads no Playwright traces.
- Verified ✓ (`routes.smoke.spec.ts:30-31`; `todo.md:244,253,264`; 0 axe references in `web/` and `.github/`; screenshot spec uses only `page.screenshot`).

**Impact:** UI regressions ship green: empty banners, 4xx/5xx responses and a11y failures. "Done" is still declared from checklists.

**Root cause:** The gates were written to pass, not to detect.

**Fix**
- The smoke test fails on any `console.error`, `pageerror`, unhandled rejection or same-origin response ≥ 400. An explicit allowlist covers expected cases such as Neo4j 503 when disabled.
- Add `@axe-core/playwright` per route, failing on serious and critical violations.
- Use `toHaveScreenshot` on a seeded fixture vault.
- Upload the report and traces on failure.
- Un-check the P5 axe item.

**Verify**
- An injected `console.error` and an injected 500 make the smoke test fail.
- Removing an `aria-label` makes the axe step fail.

### OPS-12 [High] Risky backend paths have no tests

**Evidence**
- These have 0 tests:
  - auth middleware: token, Host, Origin, session. Every test forces `TAS_DISABLE_API_AUTH=1` (`conftest.py:19`)
  - vault traversal (`../`, absolute, drive/UNC, ADS)
  - the 403/422 rules
  - `reparse` and `migrate v2`
  - `/api/events`
  - conflict resolve, retention, the vault watcher and atomic writes
- The `fail_cdn_suffixes` failure-injection helper exists (`tests/helpers/corpus_transport.py:16-45`), but no test uses it.
- Untested modules total 3,615 LOC. They include:
  - `graph/neo4j_store.py` 469
  - `pipeline/reparse.py` 148
  - `migrate/v2.py` 133
  - `cli.py` 165
  - `config_persist.py` 120
  - `web/security.py` 104
  - `store/migrate_runner.py` 50
- The doc 14 R1 exit scenarios are unverified.
- The golden harness excludes `_`-prefixed notes and `_Changes`/`_Dashboards`/`_Meta`, and strips `page_id` (`tests/golden/harness.py:11-14,33-37`).
- Verified ✓:
  - `conftest.py:19` matches.
  - `git grep` over `tests/` finds 0 hits for `LocalApiGuard`, `api_token`, `system/session`, `reparse`, `migrate`, `/api/events`, `retention`, `watcher` and `atomic`.
  - `fail_cdn_suffixes` appears only in its helper.
  - The LOC figures were not re-measured.

**Impact:** The highest-blast-radius code is unguarded: auth, file writes, migrations and history rebuild. This is how OPS-1 and OPS-3 went unnoticed.

**Root cause:** Tests were written per phase, not per risk.

**Fix:** Write a risk-based test plan that covers each row of the [Test-gap map](#test-gap-map). Add `pytest-cov` with a per-package floor that ratchets up.

**Verify:** CI publishes a coverage report, and every listed scenario has a named test.

## Medium

### OPS-13 [Medium] Non-idempotent build mutates the tracked `web/index.html`
- **Evidence:**
  - `theme-first-paint.mjs:53-56` replaces from `lastIndexOf("<script>")` but keeps the preceding whitespace.
  - The `<script>` indentation grew 4 → 4 → 8 → 24 → 36 → 48 → 68 → 76 → 112 → 116 → **132** spaces over 11 builds.
  - Every `npm run build` dirties the tracked file.
- **Fix:** Move the injection into a Vite `transformIndexHtml` plugin, or replace the whole line idempotently. In CI, assert a clean `git diff` after the build.
- **Verify:** After two runs of `npm run build`, `git status` is clean.

### OPS-14 [Medium] Dockerfile reproducibility and supply chain
- **Evidence:**
  - There is no `.dockerignore`, so `COPY web /web` (`Dockerfile:9`) copies the host's 469 MB `web/`, including Windows-native `node_modules`.
  - Without a wheelhouse, pip runs with `--trusted-host` for PyPI (`Dockerfile:47-55`), which disables TLS verification.
  - Supercronic is downloaded without a checksum and for amd64 only (`:32-34`, B-L1).
  - Base images are unpinned, and there is no SBOM or scan.
- **Fix:**
  - Add a `.dockerignore` (`**/node_modules`, `data/`, `vault/`, `.venv/`, `.git/`, `weave-shadcn/`, `docs/reference/`, `build/`, `.vs/`, `**/__pycache__`, `.env`) and copy only what the web build needs.
  - Make `--trusted-host` opt-in (`ARG PIP_TRUSTED=0`) and use the CA bundle from `docker/certs`.
  - Pin the supercronic checksum per `TARGETARCH`, or drop supercronic (OPS-7).
  - Pin base image digests, kept current by Renovate.
  - Build multi-arch with `buildx --sbom --provenance` and run trivy.
- **Verify:** Builds on Windows and Linux produce the same web-stage layer digest, and trivy reports no high or critical issues.

### OPS-15 [Medium] Dependency hygiene: unused deps, core ≠ extras not implemented, no lock
- **Evidence:**
  - `deepdiff` and `numpy` are core deps (`pyproject.toml:9,15`) with 0 imports.
  - `neo4j`, `networkx` and `rdflib` appear both as core deps and in the `graph` extra (`:14,16,20,31`), which contradicts doc 11 §1.5.
  - There is no lock file. `docker/requirements-freeze.txt` is stale and unreferenced.
  - `@codemirror/autocomplete` and `@lezer/markdown` are unused.
  - `.npmrc` sets `legacy-peer-deps=true`, which hides peer conflicts.
  - `sqlalchemy` is needed only for the APScheduler job store (`web/scheduler.py:7,79-80`), and that isn't documented.
- **Fix:**
  - Remove `deepdiff` and `numpy`. Move the graph deps into extras and import them lazily.
  - Adopt `uv.lock` or pip-tools, and delete the freeze file.
  - Plan the react-router v7 migration, and ask the weave team about making TipTap optional.
  - Drop `legacy-peer-deps`.
- **Verify:** In a fresh venv, `pip install .` then `import tas_sync.web.app` works without the graph deps. `npm audit --omit=dev` shows no moderate+ findings, or each one has an accepted-risk note.

### OPS-16 [Medium] PageRank is silently disabled for every install (missing scipy)
- **Evidence:**
  - networkx 3.7 `pagerank` requires scipy. The `ModuleNotFoundError` is swallowed (`ontology/project.py:465-467`).
  - In the real-DB snapshot, 0 of 20,000 sampled entities (66,898 total) have `pagerank > 0`.
  - `neo4j_store.py:265` orders results by pagerank, so that ordering has no effect.
- **Fix:**
  - Add `scipy` to the `graph` extra, or use a pure-Python power iteration.
  - Log a warning instead of silently zeroing.
  - Add a regression test asserting a non-zero rank on a 3-node cycle.
- **Verify:** After `graph rebuild`, the count with `pagerank>0` equals the number of non-isolated nodes.

### OPS-17 [Medium] Repo hygiene: ~8.5 MB of tracked junk and latent ignore traps
- **Evidence:**
  - These paths are tracked:
    - `build/`: 56 files, 4.1 MB
    - `.vs/`: 6 files, 3.8 MB, including Copilot index DBs
    - `obj/`, `tmp_dbg_sync/`, `tmp_dbg_sync2/`
    - `source/tas_sync.egg-info/` (B-L5)
    - `web/test-results/.last-run.json`
  - The unanchored `data/`, `staging/` and `dist/` rules (`.gitignore:7,9,12`) already ignore files they shouldn't: `source/tas_sync/data/defaults.yaml`, `tests/fixtures/data/page.html` and `source/tas_sync/vault/staging/plan.py`. This is the same bug class as the `vault/` lesson.
  - `web/public/` is ignored (`.gitignore:20`).
- **Fix:**
  - Run `git rm -r --cached` on the paths above plus `source/tas_sync/web/static`.
  - Anchor the ignore rules (`/data/`, `/staging/`, `/dist/`, `/build/`, `/.vs/`, `/obj/`, `/web/test-results/`, `/web/e2e/screenshots/`).
  - Un-ignore `web/public/`.
  - Add a CI check that `git ls-files` is empty for those paths and that `git check-ignore` matches nothing under `source/**`, `web/src/**` or `tests/**`.
- **Verify:** The hygiene step passes, and a fresh clone shrinks after `git gc`.

### OPS-18 [Medium] No release engineering or governance files
- **Evidence:**
  - Versions disagree: pyproject `0.1.0` (never bumped), web `0.2.0`, user agent `tas-sync/0.1`.
  - There are 0 tags, no release workflow, and no `CHANGELOG`, `LICENSE`, `SECURITY.md`, `CONTRIBUTING.md` or `CODEOWNERS`.
  - The vendored `web/vendor/adsk-weave-shadcn-1.1.0.tgz` (2.7 MB) has no `license` field.
  - `origin` is a personal GitHub account.
  - Distribution and licence status of the `@adsk` package, the Neo4j Enterprise image and the Artifakt fonts must be confirmed with the appropriate internal owners. This is a governance item, not a legal interpretation.
- **Fix:**
  - Derive the version from git tags (setuptools-scm or hatch-vcs) and share it with the web build.
  - Generate the changelog with Release Please or towncrier.
  - Add a release workflow that publishes the wheel (with the UI), a GHCR image and checksums.
  - Add the governance files and `tas-sync --version`.
- **Verify:** Tagging `v0.3.0` produces the artifacts, and the About page shows the same version.

### OPS-19 [Medium] Docs drift and false "done" claims
- **Evidence:**
  - The v2 plan docs (`v2/README.md:3`, `11:3`–`17:3`) still say "proposed", "no code changed" or "in progress", although todo marks R0–R9 and P0–P5 done.
  - `SPEC.md:63` and `README.md:99` misstate token behaviour: auth is disabled on loopback (`security.py:27-38`).
  - NVL is still documented (`README.md:134,188`, `SPEC.md:55`).
  - `.env-example` lacks 7 `TAS_*` keys. That gap led to an unparsable `.env` line, which produces 7 warnings per test run.
  - These todo items are marked done but aren't: R6 generated models, R9 static/egg-info, the axe gate.
- **Fix:**
  - Adopt the docs IA below.
  - Generate a config reference from `Settings`.
  - Banner and archive superseded plans.
  - Link exit criteria to the tests that prove them.
  - Have `doctor --env` flag unparsable lines and unknown `TAS_*` keys.
- **Verify:** A docs-lint CI step checks links and confirms every `TAS_*` in the code appears in the config reference.

### OPS-20 [Medium] CI design gaps beyond "it doesn't run"
- **Evidence:**
  - Coverage of the matrix is thin: no OS matrix (the primary dev OS is Windows) and a single Python 3.13, although `requires-python` is `>=3.11`.
  - Hardening is missing: no pip cache, no `permissions`/`concurrency`, and actions are pinned by tag.
  - There are no artifacts and no nightly canary (doc 14 §3.5).
  - There is no format check, no audit and no secret scan.
  - The Docker image is built but never run.
- **Fix:**
  - Add the jobs:
    - `lint`
    - `test-py` (ubuntu/windows × 3.11/3.13)
    - `test-web`
    - `e2e` (seeded sandbox, artifacts)
    - `package` (wheel smoke)
    - `docker` (compose smoke)
    - `security` (pip-audit, npm audit, gitleaks, CodeQL)
    - `canary` (nightly scoped live sync of `applications_v1`, opening an alert issue on failure)
  - Set `permissions: contents: read` and `concurrency: ci-${{ github.ref }}`.
  - SHA-pin actions via Renovate.
- **Verify:** A workflow run shows all jobs, and the nightly canary reports.

### OPS-21 [Medium] DX friction: many steps, hidden traps, Windows quirks
- **Evidence:**
  - First success takes ~12–13 steps across two toolchains, including the undocumented `vault_dir` fix (OPS-9).
  - End users have no installable artifact.
  - There is no task runner, pre-commit, devcontainer, `.editorconfig` or `tas-sync init`.
  - Windows quirks:
    - `.gitattributes` pins only `docker/*.sh`, so `crontab`, `Dockerfile` and `config/*.yaml` are CRLF in the working tree.
    - 18 notes have paths ≥ 260 chars and work only because `LongPathsEnabled=1`.
    - `tas-sync.pyproj` has 223 `Folder Include` entries.
    - The venv lacks setuptools.
- **Fix:**
  - Add a `justfile` or `noxfile` with `bootstrap`, `dev`, `test`, `lint`, `e2e`, `build`, `docker` and `release`.
  - Add pre-commit with ruff, format, line-ending, large-file and detect-secrets hooks.
  - Set `.gitattributes` to `* text=auto eol=lf` plus binary rules.
  - Add `tas-sync init` and `doctor --env` checks: bundle present, writable dirs, path budget, port free, `.env` parse, Neo4j reachable, one CDN probe.
  - Add a devcontainer.
  - Prune the pyproj and bind its interpreter to `.venv`.
- **Verify:** On a clean runner, `just bootstrap && just dev` reaches a working dashboard.

## Low

| ID | Title | Evidence | Fix | Verify | Effort |
|---|---|---|---|---|---|
| OPS-22 | Test-suite code quality | Two duplicate tautological Cypher tests (`tests/test_web_api.py:44`, `tests/test_p0_foundation.py:82`). Module-level `app` mutated across tests (`test_graph_plugin.py:35` reload). Shared `event_bus` with an un-awaited publish. 31 unsorted and 17 unused imports in tests. `tsconfig` excludes e2e and config files | `create_app(settings)` per test. Fresh `EventBus` fixture. Real read-only Cypher enforcement test. `tsconfig.node.json` | `-W error::RuntimeWarning` passes; `tsc -p tsconfig.node.json` is clean | M |
| OPS-23 | Ops leftovers from the v1 audit | B-L2: `cron.log` is never rotated (`docker/crontab:2`). B-L4: health returns absolute paths (`system_router.py:62-63`). Legacy SSE `/api/runs/{run_id}/events` still mounted (`web/app.py:61-85`). 30 s healthcheck timeout | Log to stdout or rotate. Redact paths unless authenticated. Remove the legacy endpoints | No `cron.log` growth; unauthenticated health has no paths | S |

## Test-gap map

| Critical behaviour | Current test | Gap / action |
|---|---|---|
| Isolation from real vault/data | Per-test YAML `vault_dir`; path checks disabled globally | Env and `.env` override it (OPS-3). Add a central sandbox fixture and a canary assertion |
| Hermeticity | None | `.env` values and live GitHub calls leak in (OPS-4). Add test-mode settings and `pytest-socket` |
| Auth guard per bind mode | None (`TAS_DISABLE_API_AUTH=1` everywhere) | Auth matrix including spoofed `Host: localhost` (OPS-1) |
| Vault path safety, 403/422 rules | None | Hypothesis fuzz plus rule tests |
| Fetch failure ⇒ note unchanged | Helper exists, unused | Failure-injection golden scenario |
| reparse ≡ sync | None | Golden equality test |
| `migrate v2` | None | Run on an R0-schema fixture DB and assert |
| SSE `/api/events` | None | Snapshot plus Last-Event-ID test |
| CLI | None | `CliRunner` smoke |
| Retention, watcher, atomic writes, conflict resolve | None | Unit tests |
| MOCs, digests, dashboards, `page_id` | Excluded or stripped by the golden harness | Include them, normalise volatile fields individually, keep `page_id` |
| Installed package | None | Wheel install plus golden sync job (OPS-5) |
| UI console, network, a11y, visual | React #185 check only | Strict smoke, axe, `toHaveScreenshot` (OPS-11) |
| API contract | `openapi.json` drift check only | Response models, generated `models.ts`, schemathesis (OPS-10) |
| Coverage | Not measured | `pytest-cov` with a ratchet |

## Docs inventory & proposed docs IA

**Current**
- `README.md`/`SPEC.md` are stale on token behaviour, "UI not committed" and NVL.
- `docs/plan/00–03` and `v2/10–17` carry outdated status lines.
- `docs/tasks/todo.md` has false `[x]` items.
- `web/e2e/README.md` is stale.
- `.env-example` is incomplete.
- There is no CONTRIBUTING, CHANGELOG, SECURITY or LICENSE file.

**Proposed**
- `docs/user-guide/`: install, first sync, Obsidian setup, workflows, troubleshooting.
- `docs/admin/`: Docker/compose, a config reference generated from `Settings` (including env vars), the security model per deployment mode, and backup, upgrade and migrations.
- `docs/architecture/`: an overview plus ADRs (CDN scraping, SQLite plus WAL, protected regions, optional graph plugin, single-worker jobs).
- `docs/api/`: generated OpenAPI rendered with Redoc.
- `CONTRIBUTING.md` (dev setup, golden updates, release) and `CHANGELOG.md`.
- Archive `docs/plan/00–03` and `v2/10–17` to `docs/archive/` with "implemented in / superseded by" banners. Keep one living `ROADMAP.md` whose items link to their proving tests.

## Strengths to keep

- **The golden harness passes.** It covers 6 notes × 2 TOCs, 200→304 idempotency, a single `page_version` on repeat runs, scoped sync and `--update-golden`. Its MockTransport helpers are reusable for failure injection.
- **TypeScript runs in strict mode and is clean**, with 35 focused unit tests.
- **The CI skeleton has the right shape:** python, web, e2e, docker and drift jobs. It just needs to run, be pinned and be strict.
- **The Dockerfile is a good base:** multi-stage build, non-root uid 10001, env-based paths, corporate-CA support, offline wheelhouse support and a healthcheck hook.
- **Python 3.11 compatibility holds** (`ruff --target-version py311` is clean).
- **The Windows dev path is supported** (VS solution, launch/tasks profiles, PowerShell instructions).
- **The process artefacts are valuable** (`lessons.md`, `AGENTS.md`, `PROMPT_HISTORY.md`). Enforce them through tests and CI, not checklists.

## Planned but not implemented

| Ref | Plan | Status |
|---|---|---|
| 14 §3.5 | Nightly live canary | ❌ absent |
| 14 §3.2 | Old-vs-new diff report on real data | ❌ absent |
| 14 §3.4 | Manual Obsidian check recorded | ❌ no record |
| 14 R9 | Stop committing `web/static`; untrack egg-info | ⚠️ partial: `index.html`, 2 assets and egg-info still tracked |
| 14 R9 exit | `docker compose up` on a clean machine works end-to-end | ❌ OPS-5, OPS-7, split config |
| 14 R1 exit | reparse ≡ sync; fetch failure ⇒ note unchanged; migration on a real-DB copy | ❌ no tests (OPS-12) |
| 14 R1 stretch | Corpus toward ~25 pages | ❌ 6 notes |
| 11 §1.5 / 14 R8 exit | Core installs without graph deps | ❌ OPS-15 |
| 11 §1.6 / 14 R6 | Response models, generated TS client | ❌ 0/56 typed (OPS-10) |
| 12 §9 / 17 P5 | Visual and axe gates | ❌ OPS-11 |
| 16 V0/V1 exit | Playwright expand-300 plus edit/save; XSS vitest plus manual MOC check | ❌ unchecked (`todo.md:244,253`); sanitizer has 1 test |
| 01 B-H3 | Templates as package data | ⚠️ only `TAS_CONFIG_DIR` (OPS-5) |
| 01 B-L1 / B-L2 / B-L3 / B-L4 / B-L5 | Supercronic checksum/arch; cron log rotation; Neo4j ports and `changeme`; health path leak; egg-info tracked | ❌ all open (B-L3 → OPS-1) |
| 13 D3 | Fonts shipping | ⚠️ placeholder README only, and `web/public/` is ignored. Font distribution to be confirmed with the appropriate internal owners |
