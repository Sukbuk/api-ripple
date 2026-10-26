# 11 — Target Architecture (backend & data)

Status: proposed · Supersedes the pipeline/vault parts of `SPEC.md` once implemented.
Decisions (confirmed 2026-10-14): **protected regions** for editing generated notes · **APS docs at any granularity** for URL sync (source / subtree / page) · **graph features kept but optional** · **fix weave-shadcn upstream** + app-side adapters.

## 1. Principles

1. **The vault is the product contract.** Layout, filenames, frontmatter keys, MOCs, digests and dashboards are specified ([§3](#3-vault-contract-v2)) and guarded by golden-file tests. "Same output" = same contract; content gets *more* faithful (bug fixes are catalogued as intentional diffs).
2. **A note is a pure function** `render(toc_entry, document(content_hash), links_index, user_region)`. Same inputs → byte-identical file, whether the page came from a 200, a 304, a fetch failure (last good document), `reparse`, or `render`.
3. **Stable identity, versioned content.** Pages are keyed by their TOC/portal path, never by the CDN build slug. A *version* exists only when normalised content changes.
4. **Incremental, manifest-driven vault writes.** Never `rmtree` a vault folder. The writer only touches files it owns (manifest) and only within the scope of the current run.
5. **Core ≠ extras.** Sync/vault/diff/UI work with zero graph code installed. Graph/Neo4j/RDF are a plugin with its own extras (`pip install tas-sync[graph,neo4j]`).
6. **Typed seams.** Pydantic response models on every endpoint → OpenAPI → generated TS client. No `dict` responses, no `any` imports.

## 2. Module layout

```
source/tas_sync/
  core/            settings, paths (path_safety), logging, clock, errors
  sources/         SourceSpec, sources.yaml repo, TargetResolver (URL → scope)
  discovery/       TOC fetch + walk → TocEntry (unchanged logic, new identity)
  fetch/           FetchClient (conditional GET, Retry-After, per-host headers)
  parse/           html_parser (text extraction fixed), models, PARSER_VERSION
  render/          markdown renderer, link rewriter, templates, RENDER_VERSION
  store/           migrations/, repositories: pages, documents, versions, changes, runs, manifest, jobs, state
  diff/            semantic (structured) + text (markdown) diff
  vault/           VaultWriter (plan/apply), regions (protected-region parser), digests, index (note FTS, links)
  pipeline/        stages + SyncService orchestrator (sync, reparse, render share stages)
  sdk/             SDK tracker (tags, npm, OpenAPI tree) — failure-isolated
  web/             app factory, routers (thin), jobs, event_bus, scheduler, security
  plugins/graph/   ontology, projection, exports, neo4j (+ routers, job kinds, post-run hook)
```
`run.py` (518 LOC, orchestration+render+digest+vault policy) and `store/db.py` (1,129 LOC) are dissolved into the above. `cli.py` becomes a thin Typer layer over `SyncService`.

## 3. Vault contract v2

Unchanged from today (parity):
- Notes: `APS/{api_title}/{breadcrumb[:-1]…}/{note_name}.md` (e.g. `APS/Forma APIs/API Reference/HTTP Specification/Assets/Assets/POST assets-batch-create V2.md`).
- MOC per API: `APS/{api_title}/_{slug}.md`. Dashboards `_Dashboards/{Overview,Coverage,Recent Changes}.md`, `_Meta/Run Log.md` from `vault-templates/`.
- Frontmatter keys: `aps_api, source_id, api_title, doc_version, page_kind, display_name, portal_url, cdn_source, content_hash, first_seen, last_changed, http_method, endpoint_path, scopes, tags`.

Changed (intentional, documented in the migration digest):
| Area | v2 |
|---|---|
| Identity | + `page_id` frontmatter key (stable, see §4) |
| Body | Prose always present (stored document, not snapshot); HTTP notes include endpoint description, auth context, data format, body-is-array note, Request/Response sample labels, fenced code with language |
| Text | Node text joined with spaces; status rows `201 Created`; table cells escape `|`, newlines, and `<…>` (→ `` `<token>` `` or `&lt;`) |
| Prose | Real headings (no `[## X](#x)`), single H1, portal-relative links → `[[wikilink]]` when target note exists else absolute portal URL; images → absolute CDN URL by default; opt-in `vault.download_images` downloads to `_Assets/{source_id}/` and links locally (D2 — confirmed) |
| Tags | Obsidian-safe (`aps/dx-sdk-beta_v7-2-0`), no collisions between MOC slugs |
| Frontmatter | YAML emitted by `yaml.safe_dump` (no `&` escapes) with stable key order |
| Changes | `_Changes/` is **append-only**: one digest per run (`YYYY-MM-DD HHmm {scope} Digest.md`) + weekly roll-up; never deleted |
| Removed pages | Moved to `_Archive/APS/…` with `status: removed`, `removed_at` (keeps backlinks resolvable). *Decision D1 — confirmed.* |
| Protected regions | See §7 |

## 4. Identity & data model

**`page_id`** = `{source_id}:{url_path chain joined by "/"}` (e.g. `acc_v1:reference/http/assets-assets-batch-create-POST-v2`), derived from TOC `url_path` (same input as `portal_url`). `cdn_source` becomes a mutable attribute. Collision guard: if two TOC leaves share a chain, suffix with the TOC position index and log a warning.

Schema (SQLite, WAL; numbered migrations in `store/migrations/NNN_*.sql`, `schema_version` table):

```
sources(id PK, title, enabled, scope_json, added_from_url, created_at)
pages(page_id PK, source_id, display_name, breadcrumb_json, portal_url, cdn_source,
      note_path, kind, status[active|removed], first_seen_run, last_seen_run, last_changed_run,
      etag, last_modified, current_version_id)
documents(content_hash PK, parser_version, model_json /*full, incl. prose*/, normalized_hash, created_at)
page_versions(id PK, page_id, version_no, content_hash, normalized_hash, run_id, created_at,
              markdown /*generated region as rendered*/, render_version)
changes(id PK, run_id, page_id, from_version_id, to_version_id,
        event[added|removed|modified|moved|renamed], category[page|endpoint|param|body|status|scope|sample|prose|sdk],
        path /*e.g. response.201.results[].id*/, before_json, after_json,
        severity[breaking|additive|docs], origin[upstream|tool])
runs(id PK, kind[sync|reparse|render], scope_json, status[running|success|partial|failed|cancelled|interrupted],
     started_at, finished_at, stats_json, error_json, job_id)
vault_manifest(note_path PK, page_id NULL, owner[tool|user], generated_sha, written_at)
note_index(note_path PK, title, kind, mtime) + note_fts(fts5: title, body) + note_links(src, dst)
jobs, job_logs, app_state, ui_prefs   (as today)
plugins/graph: entities, edges, entity_fts (unchanged, keyed by page_id)
```
- `page_versions` row is created **only when `normalized_hash` changes** (normalisation strips build slugs, whitespace, script/style, CDN asset hashes). Same upstream bytes → no row.
- `origin=tool`: when `parser_version`/`render_version` bumps re-derive output, versions are recorded but tagged `tool`, so the Changes UI can hide tool-induced diffs by default.
- Raw HTML store stays content-addressed (`data/raw`), plus retention: keep raw for every `page_versions.content_hash`; prune others after N days (D5).

## 5. Pipeline

```
resolve scope ─► discover (TOC) ─► plan fetch ─► fetch (cond. GET) ─► parse ─► version ─► diff ─► render ─► vault plan ─► vault apply ─► digest ─► post-run hooks
                                                        │304/fail: load last document ┘                                     │ (graph plugin, notify)
```
Stage contracts (all synchronous, pure where possible, unit-testable):
| Stage | In → Out |
|---|---|
| `ScopeResolver` | job params (`sources`, `subtree`, `pages`) → `SyncScope` |
| `Discover` | scope → `[TocEntry]` + `discovery_complete` per source (any TOC failure ⇒ incomplete) |
| `Fetch` | entries → `FetchResult(200 html | 304 | failed)`; honours `Retry-After`; 404 → TOC refresh once per source (cached) |
| `Parse` | html → `PageDocument` (full model); `PARSER_VERSION` |
| `Version` | (page_id, document) → new `page_versions` row iff normalized hash changed |
| `Diff` | (prev version, new version) → `[ChangeItem]` (§6) |
| `Render` | (TocEntry, document, links index) → generated region Markdown; `RENDER_VERSION` |
| `VaultPlan` | desired notes for scope + manifest + disk → `[Write|Move|Archive|Skip|Conflict]` |
| `VaultApply` | plan → atomic per-file writes (temp + `os.replace`), manifest update |
| `Digest` | run changes → `_Changes/…md` + `data/reports/{run}.json` |

- **Failure semantics**: fetch failure ⇒ render from last stored document (now complete, so no empty notes). Removal/archive actions only for sources with `discovery_complete` **and** fetch-failure ratio ≤ `1 - success_threshold`; otherwise run ends `partial` with removals deferred. No staging folder, no swap — the `success_threshold` governs *destructive* actions only.
- **SDK stage** is isolated: any exception ⇒ warning + `partial`, never `failed`; state not persisted on error.
- **`reparse`** = `Parse→Version→Diff→Render→Vault` from raw (no network), changes tagged `origin=tool`. **`render`** = `Render→Vault` from stored documents (template tweaks). Both share code with sync (fixes incomplete `reparse.py`).
- **Lock**: cross-process lock (existing `sync_lock`) acquired **before** any work, held for all vault-writing kinds.
- **Dry run**: `VaultPlan` is exposed (`tas-sync run --plan`, `GET /api/jobs/{id}/plan`) so the UI can preview "N writes, M archives, K conflicts" — cheap because plan and apply are separate.

## 6. Diff engine v2

1. **Semantic diff** over a normalised endpoint model with *keyed* collections: headers/URI/query/body params by `path`, status codes by `code`, response bodies by `status_code` then `path`, scopes as a set, samples by (`kind`,`index`), plus `description`, `auth_context`, `data_format`, `resource_url`, `method`. Generic recursive comparer → `ChangeItem(category, path, before, after)`.
   Severity rules: removed param/field/status, `required` false→true, type change, method/URL change, scope added ⇒ **breaking**; added optional field/status/scope removed ⇒ **additive**; descriptions/samples/prose ⇒ **docs**.
2. **Text diff** of the generated Markdown between any two `page_versions` (stored `markdown`), served raw to the UI (CodeMirror merge computes hunks) and as unified patch (`difflib`) for digests/exports.
3. Prose pages: section-level diff (by heading) → `category=prose`, `path=#heading-slug`.
4. Page events: `added`, `removed` (from discovery), `moved` (breadcrumb/note_path change with same `page_id`), `renamed` (display name).
5. SDK: tags/npm versions and OpenAPI file digests → `category=sdk` changes attached to a synthetic `page_id` per repo.
Interval summaries are queries, not files: `changes WHERE run_id BETWEEN a AND b` grouped by API/page/severity; the digest writer and the UI use the same query.

## 7. Protected regions (editing model)

```markdown
---
<tool-owned keys…>
page_id: acc_v1:reference/http/assets-assets-batch-create-POST-v2
my_key: kept verbatim            # unknown keys are user-owned and preserved
tags: [aps/acc, aps/http, my-tag] # tool keeps its tags, preserves user-added ones
---
<!-- tas-sync:begin v=2 sha=3f9c… -->
# POST assets-batch-create V2
…generated body…
<!-- tas-sync:end -->

## Notes
Anything below the end marker is user-owned and never rewritten.
```
- Writer rewrites only the frontmatter tool keys and the text between markers; everything after `tas-sync:end` is preserved. Markers are HTML comments (invisible in Obsidian reading view). Notes created before v2 get markers on first v2 render (user region empty).
- **Drift** (generated region edited outside the app, e.g. in Obsidian): `sha` mismatch ⇒ the edited copy is saved to `_Meta/Conflicts/{date}/{note_path}`, generated region is restored, a `conflict` row + UI badge + toast are raised. Never silent, never lost.
- **User-owned files**: any file not in `vault_manifest` (anywhere, incl. inside `APS/`) is never modified, moved or deleted by sync. App-created notes default to `Notes/`.
- API enforces the same rules (§8): generated region is read-only.

## 8. HTTP API (v2, all typed)

Vault (new):
| Endpoint | Purpose |
|---|---|
| `GET /api/vault/tree?path=&depth=1` | Lazy tree: folders/files, `owner`, `page_id`, badges (`changed_in_run`, `conflict`, `removed`) |
| `GET /api/vault/file?path=` | `{frontmatter, body, regions[{kind,from,to}], etag, page_id, owner}` |
| `PUT /api/vault/file` `{path, content, if_match}` | User files: full write. Generated notes: only user region + user frontmatter keys accepted (server re-validates); `409` on etag mismatch, `422` if generated region altered |
| `POST /api/vault/file` · `POST /api/vault/move` · `DELETE /api/vault/file` | Create/move/delete — **user-owned only** (generated → `403` with hint "exclude page in Sources instead") |
| `GET /api/vault/search?q=&kind=&source=` | Note FTS (escaped) with snippets |
| `GET /api/vault/backlinks?path=` · `GET /api/vault/links?scope=` | Wikilink index (vault-native graph) |
| `GET /api/vault/asset?path=` | Images/attachments (path-safe) |
| `GET /api/vault/conflicts` · `POST /api/vault/conflicts/{id}/resolve` | Drift handling |

Pages, versions, diffs, changes:
| Endpoint | Purpose |
|---|---|
| `GET /api/pages?source=&q=&status=` · `GET /api/pages/{page_id}` | Page catalogue (TOC metadata, note path, current version) |
| `GET /api/pages/{page_id}/versions` | Version list with run/date/summary |
| `GET /api/pages/{page_id}/diff?from=&to=&mode=text|semantic` | Both Markdown texts + unified patch, or change items |
| `GET /api/changes?from_run=&to_run=&since=&source=&severity=&event=&category=&origin=&q=&page=` | Paginated, filterable |
| `GET /api/changes/summary?from_run=&to_run=` | Interval summary (counts by API/severity/event) |
| `GET /api/changes/digest?from_run=&to_run=&format=md|json` | Export |
| `GET /api/runs` · `GET /api/runs/{id}` | Run history (status enum shared with UI via OpenAPI) |

Sources & targets:
| Endpoint | Purpose |
|---|---|
| `POST /api/targets/resolve {url}` | Portal URL / CDN URL / TOC id → `{source_id, title, scope: source|subtree|page, node_path, page_count, preview[]}` |
| `GET/POST /api/sources` · `PATCH/DELETE /api/sources/{id}` · `POST /api/sources/{id}/validate` | Id rule `fullmatch(r"[a-z0-9][a-z0-9_.-]*")`; atomic YAML write; `scope` = whole \| include/exclude subtree prefixes |
| `GET /api/sources/stats` | Pages, last synced, last changed, failures per source |

Jobs/system/config/schedule: as today (spec 02) with fixes in §9; removed: `POST /api/runs` (legacy), `GET /api/runs/{id}/events`, `GET /api/changes/legacy`, `GET /api/export/{fmt}` side-effecting GET (→ `POST /api/jobs {kind:"export"}` + `GET /api/artifacts/{job_id}`).

## 9. Jobs, events, scheduler (corrections to spec 02)

- Job kinds: `sync {scope}`, `reparse {scope}`, `render {scope}`, plus plugin kinds (`graph_rebuild`, `neo4j_sync`, `export`) registered only when the plugin is enabled.
- **Single progress writer** (`ProgressReporter`); remove the parallel `run_progress` writer.
- SSE: new connection without `Last-Event-ID` gets **one `snapshot` only** (no buffer replay); snapshots are not appended to the replay ring; replay only for `Last-Event-ID`.
- Scheduler: validate (`CronTrigger.from_crontab`) **before** persist; `preview` advances the reference time; `misfire_grace_time`; schedule may carry a `scope` (e.g. nightly for one API, weekly for all).
- Vault file watcher (`watchfiles`) updates `note_index`, detects drift early, emits `data_changed {resources:["vault"]}`.

## 10. Sources & URL resolution

`TargetResolver.resolve(input)`:
1. `aps.autodesk.com/en/docs/{api}/{version}/{rest…}` → candidate ids `{api}_{version}` (also tries known aliases from `sources.yaml` and the TOC index cache, covering ids with `-`/`.` like `design-automation_v3`, `dx-sdk-beta_v7.2.0`).
2. Fetch TOC, walk to the node whose `url_path` chain matches `{rest}` → leaf ⇒ `page`, inner node ⇒ `subtree`, root ⇒ `source`.
3. Also accepts CDN page URLs (`developer.doc.autodesk.com/bPlouYTd/…`) and bare TOC ids.
4. Returns preview (title, page count, first N pages) — the UI then offers **Add to sources** (persisted scope) or **Sync now** (one-off scoped job).
Scoped sync only plans/writes/archives notes inside its scope — other APIs are untouched by construction (manifest scope filter), which is what makes per-source/per-page sync safe.

## 11. SDK tracker fixes
GitHub **tags** (fallback releases) with token; npm with its own `Accept`; `git/trees/HEAD?recursive=1` for OpenAPI digests; 404 repos reported as config warnings; persisted state only on success; output to digest section + `APS/_SDKs/{repo}.md` notes (new, additive).

## 12. Graph plugin (optional)
- Lives in `plugins/graph`; enabled by `features.graph` (default **on**, SQLite only) and `features.neo4j` (default **off**). Registers routers, job kinds, and a post-run hook (`graph_rebuild_after_run`).
- Fixes: never close the cached Neo4j driver (`driver = _driver(settings)`, no `with`), map `DriverError`/`ServiceUnavailable` → typed `503 neo4j_unavailable`; projection keyed by `page_id`.
- Vault-native **link graph** (from `note_links`) is core and powers backlinks + a lightweight "Links" view even with the plugin disabled.
- Exports remain (GraphML/JSON-LD/Turtle/Cypher) as plugin job kinds.

## 13. Migration from the current DB/vault (one-time, `tas-sync migrate v2`)
1. Back up `state.db` and vault (zip to `data/backups/`).
2. Build `page_id` for every `pages` row from stored breadcrumb/url_path; merge rows that differ only by CDN slug (tandem case).
3. For each page, re-parse **distinct** raw HTML hashes in snapshot order with the new parser → `documents` + `page_versions` (dedupe by normalized hash). Old `changes` kept as `category=page, origin=upstream, event=modified` legacy rows.
4. Render all notes with markers; write via `VaultPlan/Apply` (user files untouched). Emit a "Format migration" digest with `origin=tool`.
5. Verification: compare old vs. new vault — every note non-empty, same path set (± documented), frontmatter superset, golden fixtures pass.

## 14. Configuration
`settings.yaml` gains `features: {graph, neo4j}`, `vault: {archive_removed, download_images, user_notes_dir}`, `retention: {raw_days, job_log_days}`; constraints via Pydantic (`max_concurrency≥1`, `0<success_threshold≤1`); restart-required fields flagged in `/api/config/schema`. Env > yaml > defaults (unchanged).
