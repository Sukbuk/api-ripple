# Findings — Security

> Source: v3 audit, 2026-10-21, commit a7645a7 (branch feat/graph-update). Evidence gathered on sandbox copies of real data; file:line refer to that commit.
> Paths are relative to `source/tas_sync/` unless prefixed `web/src/` or `docker/`. PoCs: in-process `TestClient` on a sandbox copy of config, an 84-file vault subset and a snapshot of the real DB; no live server or Neo4j contacted.

## Summary

- **Modes:** (a) local loopback, the shipped default, auth off; (b) Docker dashboard on a LAN, auth on; (c) hypothetical shared team server with no user model.
- **Auth is off by default on loopback, and that also disables the Host/Origin guard**, so any web page can drive the full API via DNS rebinding (SEC-1). This is the dominant risk and ships by default.
- Through that surface, `PUT /api/config` can repoint `vault_dir`/`data_dir`/`config_dir`, set `ui_bind_host: 0.0.0.0` and change `neo4j_uri` with little or no validation (SEC-2).
- Vault ownership isn't enforced on the real vault (5 of 6,328 notes have a manifest row): generated notes can be edited/deleted/moved, and `trash/restore` moves any vault path anywhere (SEC-3).
- Server-side TOC fetches follow redirects with no host allowlist: an SSRF channel (SEC-4).
- Token leaks via the SSE URL (SEC-5) and `/api/system/session` (SEC-6); Cypher read-only rests only on `execute_read` (SEC-7); no security headers/CSP (SEC-8).
- Solid: frontend XSS defences, parameterised SQL, path-traversal guards, secret redaction. Prod npm tree: 7 advisories, 0 critical/high. Python deps unscanned.

## Index

| ID | Severity | Title | Effort | Verified |
|---|---|---|---|---|
| SEC-1 | Critical | Host/Origin anti-rebinding guard skipped when auth is disabled (default) | S | ✓ |
| SEC-2 | Critical | `PUT /api/config` rewrites filesystem roots and bind host with no real validation | M | ✓ |
| SEC-3 | High | Vault API ownership model not enforced on real data; trash-restore is an arbitrary move | M | ✓ |
| SEC-4 | High | SSRF via `targets/resolve` and source validate | M | ✓ (partly; see note) |
| SEC-5 | Medium | API token in URL query string for SSE | M | — |
| SEC-6 | Medium | `/api/system/session` returns the real token to any Host-allowed caller | S | — |
| SEC-7 | Medium | Cypher read-only relies on routing; APOC/LOAD CSV not blocked | M | — |
| SEC-8 | Medium | No security headers; SPA framable; no CSP backstop | S | — |
| SEC-9 | Medium | Production frontend dependencies carry known advisories | S | — |
| SEC-10 | Low | Dev toolchain critical advisories (vitest/vite/esbuild/tinypool) | S | — |
| SEC-11 | Low | Compose ships `changeme` Neo4j password and publishes Neo4j ports | S | — |
| SEC-12 | Low | GitHub token sent to non-GitHub hosts | S | — |

## Critical and High

### SEC-1 [Critical] Host/Origin anti-rebinding guard is skipped whenever auth is disabled (the default)

**Verified ✓ (web/security.py:88-89, 91, 94)**

**Evidence:** `web/security.py:83-102` — `LocalApiGuardMiddleware.dispatch()` returns via `if auth_disabled(): return await call_next(request)` (88-89) *before* `_host_ok` (91) and `_origin_ok` (94). `auth_disabled()` (27-38) is `True` for a loopback bind host with no token: the default (`ui_bind_host=127.0.0.1`; the user's `.env` sets `TAS_DISABLE_API_AUTH=1`). PoC, default mode, `Host: rebind.example:8765` + `Origin: http://rebind.example:8765`: `GET /api/config` → **200** (full config incl. paths); `PUT /api/ui-prefs/sec-check` → **200** `{"status":"ok"}`.

**Impact:** (a) A visited page can rebind DNS to 127.0.0.1 and make any API call; no Host, Origin or token check blocks it, so SEC-2/3/4 are all browser-reachable. (b)/(c) unaffected (auth on).

**Root cause:** The DNS-rebinding/CSRF guard was treated as part of "auth" instead of as a transport check that is always on.

**Fix:** in `LocalApiGuardMiddleware.dispatch`, move `_host_ok` and (unsafe methods) `_origin_ok` above the `auth_disabled()` early return so they run for every `/api` request. Keep the strict same-origin check (exact `http://127.0.0.1:<port>`/`localhost`); reject missing/foreign `Origin` on state-changing verbs; reject `Host` not in the allowlist (note `_host_ok` currently passes an empty Host). Set `SameSite=Strict` on any cookie and prefer a header token browsers can't send cross-origin as a simple request.

**Verify:** with `TAS_DISABLE_API_AUTH=1`, regression tests: `GET`/`PUT /api/*` with foreign Host → 403; foreign Origin on `PUT`/`POST`/`DELETE` → 403.

### SEC-2 [Critical] `PUT /api/config` rewrites filesystem roots and bind host with no real validation

**Verified ✓ (web/routers/config_router.py:65-88; config_persist.py:11-33, 71-87; path_safety.py:37-45, 78-79)**

**Evidence:** `vault_dir`/`data_dir`/`staging_dir`/`config_dir` go through `validate_path_updates`, but `path_safety._dir_allowed()` (`path_safety.py:37-45`) returns `True` for any **non-existent or empty** dir, and the check is skipped entirely under `TAS_DISABLE_PATH_CHECKS` (test/dev flag; `config_router.py:82`). `ui_bind_host`, `neo4j_uri`, `user_agent` are in `PERSIST_FIELDS` with **no** validation. PoC (default mode), all 200: `{"vault_dir":"…/elsewhere/new-dir"}`, `{"ui_bind_host":"0.0.0.0"}`, `{"neo4j_uri":"bolt://203.0.113.10:7687"}`.

**Impact:** With SEC-1, a browser page can (1) repoint `vault_dir` so the next sync writes tool-controlled Markdown elsewhere, (2) set `ui_bind_host: 0.0.0.0` so the next restart exposes the API to the LAN with auth still off, (3) repoint `neo4j_uri` to attacker infrastructure. In (c) this is privilege escalation to arbitrary file placement.

**Root cause:** Security-posture settings are mutable at runtime through the same unauthenticated surface; marker validation doesn't cover new/empty dirs.

**Fix:**
- Make `ui_bind_host`, `*_dir`, `neo4j_uri`, `toc_base_url`/`page_base_url` **restart-only, config-file-only**. They are already flagged `x-tas-locked-by-env` when env-set; extend to "not settable via API" (drop from the API-writable set in `config_persist.PERSIST_FIELDS` or reject in `api_put_config`).
- If they must stay API-settable: require the target dir to already contain `.tas-sync-owned` (don't auto-create); validate `ui_bind_host` against an allowlist and never widen it via API.
- Don't honour `TAS_DISABLE_PATH_CHECKS` in `serve`.

**Verify:** test that `PUT /api/config` rejects `ui_bind_host`/`*_dir`/`neo4j_uri` (400/403) unless an explicit opt-in env is set.

### SEC-3 [High] Vault API doesn't enforce the protected-region/ownership model on real data; trash-restore is an arbitrary move

**Verified ✓ (web/routers/vault_router.py:224, 240-250, 303-414; vault/fs_ops.py:95-109).** A read-only query on the live DB still returns `vault_manifest` count = 5.

**Evidence:** `vault_router.py` `PUT` (213-255), create/move/delete/folder (303-401), trash restore (404-414). Ownership comes from `vault_manifest`: `owner = manifest["owner"] if manifest else "user"` (152, 224). Only **5 of 6,328** real notes have a manifest row, so nearly every generated note is `owner="user"` and the read-only/403 rules at 240-250 never fire; create/move/delete don't check ownership at all. PoC: editing the H1 of a generated MOC → 200; `DELETE` of it → 200 (to `.trash`); `DELETE /api/vault/folder?path=APS/Authentication (OAuth)&recursive=true` → 200; `POST /api/vault/trash/restore {"trash_key":"_Dashboards","original_path":"Moved/_Dashboards"}` → **200**. `restore_trash` (`fs_ops.py:95-109`) just `shutil.move`s `trash_key`→`original_path` without requiring `trash_key` to be under `.trash/`: an arbitrary move/rename of any vault path.

**Impact:** (a) with SEC-1, a browser page can silently rewrite, delete or relocate synced docs and the user's own notes; (b)/(c) any token holder or LAN peer can. Data-integrity loss and minor data loss (deletes are recoverable from `.trash`, but the move primitive can also clobber).

**Root cause:** Ownership depends on a manifest that is nearly empty (only populated for notes written via the new VaultPlan path); `restore_trash` doesn't constrain `trash_key` to `.trash/`.

**Fix:**
- With no manifest row, derive "tool-owned" from the note itself: `tas-sync:begin` markers or `page_id` frontmatter (both available from `parse_note`).
- In `api_vault_put_file`, `api_vault_create_file`, `api_vault_move_file`, `api_vault_delete_file`, `api_vault_delete_folder`: forbid create/move/delete on tool-owned notes and on managed top-level folders (`APS`, `_Changes`, `_Dashboards`, `_Meta`).
- In `fs_ops.restore_trash`: require `trash_key` to start with `.trash/`; check the destination isn't an existing tool path.

**Verify:** tests: editing a generated region → 422; deleting a marker/`page_id` note → 403; `trash/restore` with a non-`.trash` key → 400.

### SEC-4 [High] Server-side request forgery via `targets/resolve` and source validate

**Verified ✓, narrower than first stated (web/routers/targets_router.py:48; web/routers/sources_router.py:99; fetch/client.py:56).** Both routes fetch `f"{sf.toc_base_url}/{source_id}.json"` server-side with `follow_redirects=True` and no allowlist. But `toc_base_url` is **not** API-settable: it lives in `sources.yaml`, and neither `PUT /api/config` nor `SourceCreate`/`SourcePatch` exposes it (the audit corrected itself on this). Attacker control of the destination host therefore depends on redirects from the TOC host or on editing `sources.yaml`. Also: `validate_source` enforces `^[a-z0-9][a-z0-9._-]*$`, but `resolve_target` uses any non-`http` input as `source_id` unchecked (`targets_router.py:27-28`), so extra path segments can follow `toc_base_url` (host stays fixed).

**Evidence:** `targets_router.py:28-61` builds the URL from the request body and fetches via `FetchClient`; `sources_router.py:91-111` (`validate_source`) does the same. `fetch/client.py:53-57`: `follow_redirects=True`, 60 s timeout, no host/scheme allowlist. With redirects followed, the destination is whatever the TOC host returns.

**Impact:** With SEC-1, a browser page can make the loopback server GET internal/metadata endpoints and observe results via the resolve response (`page_count`, `preview`): a browser → localhost → intranet bridge. Mainly (a) and (c).

**Root cause:** no egress allowlist; redirects followed; fetch target partly request-controlled.

**Fix:** in `FetchClient` (or a wrapper for these routes) allowlist APS CDN hosts (`developer.doc*.autodesk.com`, `aps.autodesk.com`); `follow_redirects=False` or re-validate each hop's host; block private/link-local/loopback IPs after DNS resolution; apply `_SOURCE_ID_RE` in `resolve_target`; keep `toc_base_url`/`page_base_url` config-file-only.

**Verify:** test (via `httpx.MockTransport`) that resolve/validate refuse a non-allowlisted host, a private-IP host, and a redirect to either.

## Medium

### SEC-5 [Medium] API token transmitted in the URL query string for SSE
- **Evidence:** `web/src/jobs/JobEventsProvider.tsx:66-70` builds `/api/events?token=…`; `_extract_token` (`web/security.py:74`) accepts query tokens on **every** `/api` route (PoC, token mode: `GET /api/config?token=<token>` → 200). Uvicorn logs full path+query, so the token reaches access/proxy logs and browser history.
- **Fix:** `POST /api/events/ticket` returning a 60 s single-purpose nonce for `/api/events` (or an `HttpOnly; SameSite=Strict` SSE cookie); stop accepting the long-lived token in the query; scrub `token` from access logs.
- **Verify:** `?token=` rejected on `/api/*` except an SSE ticket; log lines contain no token.

### SEC-6 [Medium] `/api/system/session` hands the real token to any Host-allowed caller
- **Evidence:** `web/security.py:97-98` exempts `/api/system/session` from the token check; `system_router.py:45-51` returns `{"auth_disabled":…, "token": api_token()}`. For GET, only the Host check gates it. PoC (token mode): `Host: localhost` → 200 with the configured token. With auth off it returns `{token:null}`, so this matters only in (b)/(c).
- **Fix:** require same-origin `Origin` / `Sec-Fetch-Site: same-origin`; never return the token to cross-site callers.
- **Verify:** cross-site `Origin` or `Sec-Fetch-Site: cross-site` → refused.

### SEC-7 [Medium] Cypher read-only relies on routing, not query filtering; APOC/LOAD CSV not blocked in code
- **Evidence:** `graph/neo4j_store.py:220-246` `run_cypher_read` runs the raw query under `session.execute_read` (1000 rows, 30 s) with no lexical filtering. `CALL dbms.components()`, many `apoc.*` reads and `LOAD CSV` (read-side SSRF/file read) are not writes and *may* execute. `docker-compose.yml:7` enables `apoc`. Router mounted only with `feature_neo4j` (`plugins/graph/plugin.py:16`); not exploitable unless Neo4j is configured and reachable.
- **Fix:** reject normalised queries containing write clauses, `LOAD CSV`, or `CALL` to non-allowlisted procedures; use a read-only Neo4j role; disable `apoc.import/export`/file settings; document that the console must not be exposed.
- **Verify:** `CALL dbms.components()`, `LOAD CSV …`, `CREATE (:X)` each → 400.

### SEC-8 [Medium] No security headers; SPA framable; no CSP backstop for markdown XSS
- **Evidence:** `GET /` returned no CSP, `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy` or HSTS. SPA served by `FileResponse` (`system_router.py:209-219`), no header middleware.
- **Fix:** header middleware in `web/app.py`: `Content-Security-Policy: default-src 'self'; connect-src 'self'; img-src 'self' https://*.autodesk.com data:; script-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'` (`'unsafe-inline'` styles only if needed), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`. Keep markdown-it `html:false` and DOMPurify.
- **Verify:** test the headers are present on `/` and `/api/*`.

### SEC-9 [Medium] Production frontend dependencies carry unpatched/known advisories
- **Evidence:** `npm audit --omit=dev --package-lock-only` reports 7 advisories (see Dependency advisories). React-router's open redirect matters most for this app. Tiptap has **no upstream fix**.
- **Fix:** bump `react-router-dom`, `mermaid`, `katex`; track tiptap upstream (weave is a separate workstream); don't render untrusted HTML through tiptap.
- **Verify:** CI gate `npm audit --omit=dev --audit-level=moderate`.

## Low

| ID | Title | Fix |
|---|---|---|
| SEC-10 | Dev toolchain criticals (tinypool, vitest, vite, esbuild; see Dependency advisories). Dev-only, but the README recommends the Vite dev server with `TAS_DISABLE_API_AUTH=1`. | `npm audit fix` the dev chain (vite, vitest); no Vitest UI on untrusted networks; bind Vite to 127.0.0.1. Verify: dev `npm audit` has no criticals. |
| SEC-11 | `docker/docker-compose.yml:6,26,50` default `${TAS_NEO4J_PASSWORD:-changeme}`; 8-10 publish 7474/7687; `dashboard` binds `0.0.0.0` (47); `.env-example` ships `changeme`. Neo4j reachable on the LAN with a known password (dashboard still needs the token). | Make the password mandatory (`${VAR:?}`); publish Neo4j ports only on opt-in; document reverse proxy + TLS for non-loopback. Verify: compose refuses the default password. |
| SEC-12 | `sdk/tracker.py:23-27` builds one GitHub `Authorization: Bearer` header set, reused for `registry.npmjs.org` (`:79-83`) and `raw.githubusercontent.com` (`:136`); MockTransport saw it on all three hosts. | Send it only to `api.github.com`/`raw.githubusercontent.com`; clean headers for npm. Verify: npm request has no `Authorization`. |

## Threat model

**Assets:** the vault (user and generated notes), `data/state.db` (content, history, change log), config (path roots, Neo4j password), the API token, and the host account the server runs as.

- **(a) Local loopback** (default; user's `.env`: `TAS_DISABLE_API_AUTH=1`, `ui_bind_host=127.0.0.1`). Boundary "localhost". Actors: any web page (DNS rebinding, or CSRF for calls accepted as simple requests), poisoned upstream doc HTML, a malicious shared note opened in the UI.
- **(b) Docker LAN dashboard.** `TAS_UI_BIND_HOST=0.0.0.0` → auth and Host/Origin checks on. Actor: any LAN host. Neo4j 7474/7687 also published with `changeme`.
- **(c) Shared team server (hypothetical).** No users, roles or audit; one shared token grants filesystem write + config rewrite. A design gap.

## Secure-by-default recommendations per deployment mode

**(a) Local single-user — do first:**
1. SEC-1: Host + Origin checks unconditionally (single highest-value fix).
2. Stop recommending `TAS_DISABLE_API_AUTH=1` for dev; auto-issue a token that the SPA reads from a same-origin bootstrap cross-site pages can't reach (SEC-6). Any frictionless loopback mode must still enforce strict same-origin.
3. SEC-2: `ui_bind_host`, `*_dir`, `neo4j_uri`, base URLs become config-file + restart only.
4. SEC-8 headers (cheap, broadly protective).

**(b) Docker/LAN dashboard:**
5. Require a strong `TAS_API_TOKEN` and Neo4j password (fail fast if default/empty); don't publish Neo4j ports; TLS reverse proxy with HSTS.
6. SEC-4 egress allowlist + no redirects for all server-side fetches.
7. SEC-5: SSE token out of the URL.

**(c) Shared team server (needs design work):**
8. Real authentication (SSO/OIDC), per-user identity, append-only audit log of config changes, syncs and vault writes.
9. Rate-limit job creation and expensive graph/search endpoints; cap pagination server-side. Side note: `GET /api/graph?limit=100000` returns 500 ("too many SQL variables") because `store/db.py:863` uses one `IN (…)` placeholder per node id, which breaks the feature and allows unbounded expansion. Clamp `limit` and batch the IN clause.

## Dependency advisories

Read-only `npm audit --package-lock-only`.

| Package | Sev | Advisory | Fix | Tree |
|---|---|---|---|---|
| @tiptap/core, @tiptap/starter-kit (via @adsk/weave-shadcn) | moderate | `mergeAttributes()` `__proto__` → executable DOM attribute (prototype pollution) | **none upstream** | prod |
| react-router, react-router-dom | moderate | open redirect via backslash in `<Link>`/`useNavigate` (CVE-2025-68470 bypass); constructor injection in `deserializeErrors()` | yes (≤7.17.0) | prod |
| katex (via mermaid) | low | prototype pollution bypasses trust restrictions | yes | prod |
| mermaid | low | pulls in vulnerable katex | yes | prod |
| vite, vite-node | high/mod | path traversal in optimized-deps `.map`; `server.fs.deny` bypass on Windows; launch-editor NTLM hash disclosure | yes | dev |
| vitest, @vitest/mocker | critical/mod | arbitrary file read/exec when the Vitest UI server listens; path traversal | yes | dev |
| tinypool | critical | prototype-pollution gadget → RCE in worker options | yes | dev |
| esbuild | moderate | any site can read dev-server responses | yes | dev |

**Python:** not scanned (`pip-audit` not installed); add `pip-audit` to the dev extra and CI. Versions: fastapi 0.142.2, starlette 1.7.0, uvicorn 0.54.0, neo4j 6.4.0, jinja2 3.1.6, pyyaml 6.0.3 (`safe_load` only), httpx 0.28.1. No `subprocess`/`os.system`/`eval`/`pickle`/`yaml.load` in `source/`.

## Strengths to keep

- **Secrets:** `settings_for_api` returns `None` plus `*_set` for secrets; `save_settings_yaml` skips `SECRET_FIELDS`, so they never reach `settings.yaml`.
- **SQL:** parameterised throughout; dynamic SQL only interpolates `?` counts (`store/db.py`). FTS/LIKE go through `escape_fts_query`/`escape_like`.
- **Path traversal:** `safe_vault_relative` rejects `..` and `resolve_vault_path` re-checks `relative_to(root)` after `resolve()`. Static `/assets/..%2f..` and SPA `/%2e%2e/..` probes did not escape.
- **Frontend render:** markdown-it `html:false` (`createMarkdownIt.ts:13`); DOMPurify forbids script/iframe/object/embed and strips `javascript:` (`sanitizeHtml.ts:4-10`); `BAD_PROTO_RE` blocks `javascript:/vbscript:/file:/data:` (image data URLs excepted); escaped wikilinks. The sanitised preview is the only `dangerouslySetInnerHTML` sink.
- **Auth-on guard:** with a `0.0.0.0` bind or a token set, the token, Host and Origin checks all work (LAN-IP Host → 403, no token → 401).
- **Templates:** Jinja renders Markdown, not HTML; table cells go through `escape_md_cell`.
