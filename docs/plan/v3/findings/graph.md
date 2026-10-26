# Findings — Graph, ontology & Neo4j

> Source: v3 audit, 2026-10-21, commit a7645a7 (branch feat/graph-update). Evidence from sandbox copies of real data and read-only Neo4j queries; file:line refer to that commit.
> Paths are relative to `source/tas_sync/` unless prefixed `web/src/` or `docker/`. Method: full `graph rebuild` + all 4 exports on the sandbox (parsed with networkx/rdflib), in-process `TestClient` probes, read-only Neo4j probes (no writes/pushes/prunes), a blocked-import test, and Playwright against a sandbox server with `TAS_FEATURE_NEO4J=0`.

## Summary

- **Wrong source.** The graph projects legacy `snapshots`/`page_key`, not v2 `page_registry`/`page_id`: **1,148 stale pages**, **440 duplicate page entities**, 1,176 stale SDK members, and no `note_path`, so it can't open a vault note (GRAPH-1).
- **PageRank is 0.0 for all 66,898 entities** (`scipy` missing, error swallowed): flat node sizes, alphabetical overview, a shipped Cypher example that returns zeros (GRAPH-2).
- **Cypher console is broken and unguarded.** Returning a node/rel/path or a syntax error gives 500; Neo4j down hangs **44.8 s**. The "30 s timeout" is a Cypher parameter; server timeout is `0s`; `LOAD CSV FROM 'http://…'` runs in the "read-only" transaction; APOC (190 procs) and DBMS procedures are callable (GRAPH-3, GRAPH-4).
- **Polluted vocabulary:** glued StatusCodes (`200OK`, `404Not`), all 36 Resources are host prefixes, the 58 Schemas are descriptors (`string,null`, `yes`), Endpoint labels are full URLs (GRAPH-5).
- **Relationships never reach Obsidian.** Zero note bodies contain wikilinks; 26,895 REFERENCES / 4,674 SEE_ALSO live only in SQLite/Neo4j; the Links view is empty (`note_index` 5 rows, `note_links` 0) (GRAPH-6).
- **Default UX is a hairball:** Neo4j nag when Neo4j is off, insertion-order overview, "Open in graph" focuses an undrawn node, 13.5 s load, 6–8 s per expand (GRAPH-7).
- Also: invalid/lossy exports (GRAPH-9), graph deps in core (GRAPH-10), Enterprise Neo4j image with licence pre-accepted, exposed ports and default password in compose (GRAPH-11).
- **Verdict:** plumbing is solid, but the graph answers almost none of the user's real questions. Reframe as a **vault-native relationship layer plus a question-driven "API relationship & impact explorer"**, SQLite-first, Neo4j Community as an optional mirror.

## Data stats

### Size & freshness
| Metric | Value |
|---|---|
| Entities / edges (SQLite = Neo4j mirror, 1 generation) | 66,898 / 165,490 |
| Graph built | 2026-10-19 14:25 (last sync run #13 finished 2026-10-16); no build-vs-run metadata stored |
| Source rows projected | 7,442 latest `snapshots` vs **6,294** active `page_registry` → **1,148 stale** (acc 525, bim360 365, viewer 202, tandem 56) |
| Duplicate page entities | **440** (Guide 295, SdkClass 110, Changelog 35) + 1,176 SdkMembers from stale pages |
| Dangling edges / orphans | 0 / 0 |
| PageRank > 0 | **0** (SQLite and Neo4j) |
| Full rebuild (sandbox) | ~50 s wall; projection ~17 s; heap peak ~162 MB |
| Neo4j push (real jobs 14/15) | 1 m 20 s – 1 m 40 s full mirror |
| Neo4j | 5.26.31 **enterprise**, APOC 190 procs, `db.transaction.timeout=0s`, `allow_csv_import_from_file_urls=true` |

### Entities by type
| Type | Count | Quality notes |
|---|---|---|
| Parameter | 49,681 | 21 empty labels |
| ExternalRef | 4,708 | 2,257 are internal `/en/docs/` links that failed to resolve; 50 absolute portal links never resolved |
| SdkMember | 4,075 | 1,176 from stale pages |
| SdkClass | 3,742 | 110 duplicates; HTML-escaped labels (`Lookup&lt;T&gt; class`) |
| Guide | 1,583 | 295 duplicates |
| ResponseBody | 1,456 | labelled only `200`/`201`… (974 called "200") |
| Endpoint | 1,295 | label = full URL; 1 key shared by 6 data_v2 `/commands` pages |
| Changelog | 111 | 35 duplicates |
| Schema | 58 | all descriptors: `string,null`, `array: object`, `yes`, `no`, `List of fields to use in the query.` |
| StatusCode | 53 | `200`, `200OK`, `201Created`, `201No`, `400Bad`, `400BadRequest`, `404Not`, `429Too`, … |
| Resource | 36 | all `/https:/developer.api.autodesk.com/<first-segment>` |
| SdkNamespace | 29 | mixes namespaces, property pages (`ExchangeItem.SchemaNamespace property`), API slugs |
| Api / Scope / SdkPackage / AuthContext / SyncRun | 26 / 20 / 13 / 9 / 3 | AuthContext case duplicates (`User context required`/`user context required`, `app only`/`App only`) |

### Edges by type
| Edge | Count | Edge | Count |
|---|---|---|---|
| HAS_FIELD | 70,725 | CHANGED_IN | 2,000 (hard `LIMIT 2000`, all `change_type=page`) |
| REFERENCES | 26,895 | RETURNS_BODY | 1,456 |
| HAS_TYPE | 16,073 (to junk Schemas) | REQUIRES_SCOPE | 1,369 |
| RETURNS_STATUS | 13,740 | DEFINES / HAS_ENDPOINT | 1,295 / 1,295 |
| HAS_PARAMETER | 10,094 | USES_AUTH | 1,261 |
| IN_GROUP | 6,731 | HAS_RESOURCE | 36 |
| SEE_ALSO | 4,674 | CONTAINS | 29 |
| HAS_MEMBER / DECLARES | 4,075 / 3,742 | WRAPS / DEPRECATES / HAS_RELEASE | never produced (0 Release nodes) |

### Hubs, cross-refs, FTS, UI
| Area | Result |
|---|---|
| Top hubs (degree) | Schema `string: UUID` 2,878 · `datetime: ISO 8601` 2,749 · `enum:string` 2,662 · Api `Data Exchange .NET SDK` 2,199 · StatusCode `403Forbidden` 1,281 · `400Bad` 1,155 — these dominate any expansion |
| Relative `/en/docs/` refs | exact 19,702 · fuzzy-ancestor (wrong target) 1,113 · unresolved 7,845 (6,181 dx-sdk-beta: HTML `/sdk-reference/FDXSDK/…` vs TOC `/sdk-reference/autodesk-dataexchange/…`) |
| FTS `assets batch create` | 4 matches; top labels `POST https://developer.api.autodesk.com/…`, `''` |
| FTS `source` / `http` / `portal` | 8,826 / 9,465 / 6,737 (body is raw `props_json`) |
| FTS `201` | 156; 30 identical "201" ResponseBody labels |
| `/api/search?q=assets&limit=50` | 50 entities, **0 pages** (74 pages match) |
| Load → idle (1440×900, SQLite mode) | 13.5 s (overview 503 probe ≈2.9 s + fallback + fcose); TBT 1.3 s; max long task 947 ms |
| Expand ×6 | 6.4–8.0 s each (API 2.1–2.3 s + full relayout); TBT 0.6–1.2 s; 250 → 335 nodes only |
| Cypher, Neo4j down | 503 after 44,828 ms |
| Cytoscape chunk | 171 KB gzip, lazy (fine) |

## Index

| ID | Severity | Title | Effort | Verified |
|---|---|---|---|---|
| GRAPH-1 | High | Projection uses legacy `snapshots`/`page_key`, not v2 `page_id` | M | ✓ |
| GRAPH-2 | High | PageRank silently zero everywhere | S | ✓ |
| GRAPH-3 | High | Cypher console can't return graph values; errors are 500s; 45 s hang | S–M | ✓ |
| GRAPH-4 | High | Console read-only/timeout guarantees not enforced; unbounded neighbourhood | M | ✓ (code) |
| GRAPH-5 | High | Ontology vocabulary polluted | M | ✓ |
| GRAPH-6 | High | Relationships never reach the vault; Links view empty | L | ✓ |
| GRAPH-7 | High | Graph explorer doesn't support real journeys | L | ✓ |
| GRAPH-8 | Medium | Search returns ≤ 1 page; noisy, unranked entity FTS | M | — |
| GRAPH-9 | Medium | Exports invalid or lossy, served stale | M | — |
| GRAPH-10 | Medium | Graph deps are core deps; graph API missing from OpenAPI | M | — |
| GRAPH-11 | Medium → High for distribution | Compose Neo4j: Enterprise, licence pre-accepted, exposed, default password, mandatory | S | ✓ (spot-check) |
| GRAPH-12 | Medium | Ineffective/unbounded limits; costly health probes | M | — |
| GRAPH-13 | Medium | Neo4j property model unusable for Cypher users | S–M | — |
| GRAPH-14 | Medium | Shallow change history; invisible staleness | M | — |
| GRAPH-15 | Medium | Cross-ref/SDK resolution gaps; wrong fuzzy links; endpoint collisions | M–L | — |
| GRAPH-16 | Low | Ontology is a colour/name registry, not a schema | S–M | — |
| GRAPH-17 | Low | Frontend structure & accessibility | M | — |
| GRAPH-18 | Low | Neo4j push/lifecycle and gating details | S | — |

Effort: S ≤ ½ d, M 1–2 d, L 3–5 d, XL > 5 d.

## High

### GRAPH-1 [High] Graph projects legacy `snapshots`/`page_key`, not v2 `page_registry`/`documents`/`page_id` → stale + duplicate entities, no note linkage

Verified ✓ (ontology/project.py:484; store/db.py:1022-1030; project.py:116,126,130; pipeline/page.py:160). The `.md`-suffix `note_path` rule exists but at `graph/enrich.py:29-33` (file is 34 lines), not 143-147.

**Evidence:** `project.py:484` calls `store.list_latest_snapshots()` (`db.py:1022-1030`, latest snapshot per `page_key`). 7,442 `pages` vs 6,294 `page_registry`; 1,148 stale `page_key`s from CDN slug changes; 440 duplicate page entities. `_register_page` keys Guide/SdkClass/Changelog by `page_key` (`project.py:116,126,130`). `graph/enrich.py:143-147` sets `note_path` only if `page_key` ends with `.md` (never): 0/250 API-probe nodes had one, although `page_registry.note_path` is filled for all 6,294 pages.

**Impact:** Removed/duplicated pages look live; counts are wrong; doc 11 §12 "projection keyed by `page_id`" unmet; no deep link to vault notes.

**Root cause:** R1 added `page_registry`/`documents`/`page_versions` but the projection was never migrated; v1 `snapshots` is still written (`pipeline/page.py:160`) and drives the graph.

**Fix:** Project from `page_registry WHERE status='active'` ⨝ `page_versions` (current_version_id) ⨝ `documents.model_json`. Key page entities by `page_id`; carry `page_id`, `note_path`, `portal_url`, `source_id` as props. Archived pages only as optional `status: removed`. Stop reading `snapshots`; plan to retire it.

**Verify:** Golden test: a CDN slug change yields one entity per `page_id`; page-entity count = active registry rows; every page entity has `note_path`.

### GRAPH-2 [High] PageRank silently zero everywhere

Verified ✓ (ontology/project.py:463-467; web/src/features/cypher/CypherPage.tsx:27-29; web/src/ui/adapters/GraphCanvas.tsx:55-59; graph/neo4j_store.py:265). Project venv: networkx 3.7, `import scipy` → `ModuleNotFoundError`; `scipy` absent from `pyproject.toml`.

**Evidence:** `project.py:463-467` catches `ImportError/ModuleNotFoundError` → `ranks = {}`. Sandbox min/median/max pagerank = 0.0; Neo4j `WHERE n.pagerank > 0` → 0. Example #1 (`CypherPage.tsx:27-29`) returns 0.0. `GraphCanvas.tsx:55-59` sizes `24 + pr*120` → every node 24 px. Neo4j overview orders by pagerank (`neo4j_store.py:265`) → alphabetical.

**Impact:** A headline metric is dead; reopens B-M6 ("overview orders alphabetically").

**Root cause:** Missing transitive dependency; failure swallowed without a log.

**Fix:** Log a warning and report "metrics unavailable" in rebuild results. Add `scipy` to the graph extra, or use a ~15-line numpy power iteration (numpy is already a dep). Compute importance on a **semantic subgraph** (REFERENCES/SEE_ALSO/DEFINES among pages and endpoints, excluding StatusCode/Schema/Parameter hubs), else it only says "403 is popular". Show it as "most referenced".

**Verify:** Golden-corpus test: `max(pagerank) > 0`; top 10 are page/endpoint types only.

### GRAPH-3 [High] Cypher console cannot return graph values; user errors are 500s; Neo4j-down hangs 45 s

Verified ✓ (web/routers/graph_router.py:111-123 — `-> dict[str, Any]`, only `DriverError/ServiceUnavailable/SessionExpired` mapped, else re-raised; graph/neo4j_store.py:234 inside `execute_read`; :245 `truncated = len(records) >= cap`). Runtime numbers are from the audit, not re-run.

**Evidence:** `MATCH (n:Api) RETURN n LIMIT 1` and `MATCH p=(a:Api)-[r:HAS_RESOURCE]->(b) RETURN r, p` → **500**: `PydanticSerializationError: Unable to serialize unknown type: neo4j.graph.Node` (FastAPI 0.142 infers a response model from the return annotation). `MATCH (n RETURN n` / `RETURN nosuchfn(1)` → 500 (`CypherSyntaxError`/`ClientError` unmapped). Unreachable Neo4j → 503 after **44,828 ms** (`execute_read` retry loop, default `max_transaction_retry_time`). `truncated` is `True` when exactly `cap` rows return. UI shows "Internal Server Error" (`CypherPage.tsx:79`).

**Impact:** `MATCH (n) RETURN n`, the first query anyone types, fails; typos give no feedback; a stopped container looks like a hung app.

**Root cause:** Raw driver objects returned; no typed response or error taxonomy; interactive path uses the retrying transaction function.

**Fix:**
- `to_jsonable()`: Node → `{id, labels, properties}`, Relationship → `{type, start, end, properties}`, Path → `{nodes, relationships}`, temporal/spatial → strings.
- Pydantic `CypherResult{columns, rows, truncated, elapsed_ms, notifications}`.
- `neo4j.exceptions.ClientError` → 400 `{code, message, position}`; service errors → fast 503 `neo4j_unavailable`.
- Interactive: `session.run(Query(q, timeout=…))` (no retries); driver `connection_timeout≈3 s`, `max_transaction_retry_time≈2 s`.
- `truncated` via fetching `cap+1`. Render node/rel cells as chips with "Open in graph".

**Verify:** Fake-driver API tests returning Node/Relationship/Path; syntax error → 400; unreachable URI → 503 in < 5 s.

### GRAPH-4 [High] "Read-only, 30 s timeout" console guarantees aren't enforced (SSRF, unbounded queries, admin procedures); unbounded neighbourhood endpoint

Verified ✓ (graph/neo4j_store.py:234 `tx.run(q, timeout=timeout_s)` — venv driver signature is `run(query, parameters=None, **kwparameters)`; :334-345 `depth = max(1, min(depth, 6))`, no LIMIT; docker/docker-compose.yml:7 APOC). Server-side facts (b), (d) and the path count in (e) are from the audit's read-only probes, not re-run.

**Evidence:**
- (a) `neo4j_store.py:234` binds `timeout` as Cypher parameter `$timeout`; a managed-tx timeout needs `@unit_of_work(timeout=…)`. Server `db.transaction.timeout = 0s`.
- (b) `LOAD CSV FROM 'http://127.0.0.1:1/probe.csv'` in `execute_read` → `Neo.ClientError.Statement.ExternalResourceFailed` (fetch *attempted*: outbound HTTP from the Neo4j host). `allow_csv_import_from_file_urls = true` (reads under `/var/lib/neo4j/import`).
- (c) APOC enabled (`docker-compose.yml:7`, 190 procs incl. `apoc.load.*`).
- (d) `CALL dbms.listConfig(...)` via `/api/cypher` → 200 (config disclosed). Console runs as the `neo4j` **admin** user; READ mode blocks only graph writes. DBMS admin procedures still need checking on a disposable instance.
- (e) `neighborhood()` allows depth ≤ 6, no LIMIT. Depth 3 from `403Forbidden` = **15,968,946 paths** (5 s just to count), all materialised in Python. UI never calls it.

**Impact:** Runaway queries pin Neo4j and a server thread indefinitely. With the dashboard exposed (compose binds 0.0.0.0), any token holder gets SSRF and import-dir file reads.

**Root cause:** Protection relies on access mode alone, a wrong timeout API, and permissive server defaults.

**Fix:**
- Real tx timeout (`unit_of_work`/`Query`); server `db.transaction.timeout=30s`.
- `allow_csv_import_from_file_urls=false`; disable APOC or allowlist pure functions (`dbms.security.procedures.allowlist`); empty `dbms.security.procedures.unrestricted`.
- Least-privilege console user (Enterprise RBAC `reader`); on Community, `EXPLAIN` pre-flight rejecting `LoadCSV`, non-allowlisted `ProcedureCall`, admin commands.
- Remove `/neighborhood` or cap depth ≤ 2 with `LIMIT`.
- Coordinate with `security.md` (SEC-7, SEC-11).

**Verify:** `LOAD CSV`, `CALL dbms.*`, `CALL apoc.load.*` → 400 "not allowed in console"; `UNWIND range(1,1e9)` aborts at the timeout; neighbourhood depth > 2 → 422.

### GRAPH-5 [High] Ontology vocabulary is polluted, so graph labels and answers are wrong

Verified ✓ (ontology/project.py:51-56 keeps the first 3 segments of the raw URL, i.e. scheme/host/segment; :59-63 any non-primitive string → Schema; :104 `f"{method} {path}"`; parse/html_parser.py:178-198 emits clean `\d{3}`; pipeline/constants.py:3 `PARSER_VERSION = "2.0.0"`).

**Evidence:**
- StatusCodes `200OK`, `201Created`, `201No`, `400Bad`, `404Not`, `429Too` (3,469 glued codes in stored models). Current `_status_codes` is clean, but stored `documents` (parser_version `2.0.0`) and `snapshots` hold old-parser output that 304 fetches never refresh. **Cross-scope (pipeline):** PARSER_VERSION not bumped, or no reparse ran.
- `_resource_prefix` → `/https:/developer.api.autodesk.com/construction` (36 Resources; 3 identical labels across APIs; `…/userinfo(seeAPI Basicsfor legacy endpoint support)`).
- `_maybe_schema` makes `string,null`, `yes`, `no`, `List of fields…` into Schemas → 16,073 HAS_TYPE edges.
- AuthContext not normalised (case duplicates). Endpoint label uses the full URL → `GET https://developer…` everywhere. 21 empty Parameter labels (blank Search row). HTML entities in labels (`Lookup&lt;T&gt;`).

**Impact:** Scope/resource/status/schema questions return garbage; endpoints are visually indistinguishable.

**Root cause:** No normalisation layer; raw parser strings trusted.

**Fix:** Projection `normalize.py`: status = first `\d{3}`; resource = path after host and version segment (e.g. `construction/assets v2 › projects/{projectId}/assets`); Endpoint label `METHOD /path` (host stripped) + `display_name` prop; Schema only for named types (identifier-like, PascalCase, `$ref`, SDK model classes), descriptors kept as `param_type`; AuthContext enum (`user-required`, `user-optional`, `app-only`, `none`); `html.unescape` labels; name empty params by parent path. Pipeline: bump PARSER_VERSION and trigger `reparse` on change.

**Verify:** Golden-fixture tests: StatusCode labels ⊂ `^\d{3}$`; no `https:` in Resource labels; Schemas limited to named types; vocabulary snapshot test.

### GRAPH-6 [High] Relationships never reach the Obsidian vault; the Links view is empty

Verified ✓ (vault/writer.py:258; no `reindex` command in cli.py; web/src/features/links/LinksPage.tsx:36-39). Current local vault: 27 of 6,328 `.md` files contain `[[`, all underscore-prefixed MOC/dashboard files. `index_note_file` is also called from `vault/fs_ops.py:143` (UI file ops), which doesn't change the finding.

**Evidence:** Audit copy: 26 files with `[[`, all `_*.md` MOCs plus `_Dashboards/Overview.md`; zero note bodies link. The `POST assets-batch-create V2.md` note has only `[View on APS Portal](https://…)`. `note_index` 5 rows, `note_links` 0: `index_note_file` runs only when the writer writes (`vault/writer.py:258`), there's no backfill/reindex CLI, and the last sync was 96 % 304s. Links page shows "No wikilinks indexed yet".

**Impact:** The stated goal (vault for "queries, relationships, and references; graph-like viewer") is unmet. Obsidian Graph, Backlinks, Dataview and Bases see only MOC → note.

**Root cause:** Relationships modelled only in the optional plugin; renderer and indexer never wired (R1 "wikilinks — deferred"; doc 11 §12 "vault-native link graph is core").

**Fix:** Render a **Relationships** section and frontmatter in the generated region. Obsidian doesn't resolve wikilinks in YAML lists unless quoted: use `related: ["[[…]]"]`.
- Endpoint notes: `scopes: [data:read]`, `auth: user-required`, `resource: "[[…/assets]]"`, `See also:` links via `page_id → note_path`. SDK notes: "Uses types" / "Used by".
- Optional entity notes (`APS/_Scopes/data-write.md`, `APS/_Resources/…`) for real topology and Dataview/Bases queries.
- `tas-sync vault reindex`, startup/job backfill, index-on-304 when the `note_index` row is missing.
- Links page: small canvas + list, filters by from/to API.

**Verify:** Golden vault: endpoint note links its See-also targets and scope note; after backfill `note_links` > 0 and Links page non-empty; manual Obsidian graph check.

### GRAPH-7 [High] Graph explorer doesn't support real journeys (default-off Neo4j nag, meaningless overview, can't find/focus nodes, layout resets)

Verified ✓ (web/src/features/graph/GraphExplorerPage.tsx:663-678, :431, :353-366, no `features` check; web/routers/graph_router.py:50-54; store/db.py:837-893 `LIMIT ?`, no ORDER BY; web/src/ui/adapters/GraphCanvas.tsx:149-157 focus only if `ele.nonempty()`, :263-272 remove + add + layout). Current banner reads "Neo4j offline — showing SQLite subset … Set `TAS_NEO4J_PASSWORD`, run `docker compose up neo4j`, then publish to Neo4j".

**Evidence:**
- (a) With `TAS_FEATURE_NEO4J=0`, the Neo4j-offline banner (`GraphExplorerPage.tsx:663-678`) and toolbar "Publish to Neo4j" (`:430`) still show. `/api/graph/overview` calls `neo4j_health()` regardless of flag (`graph_router.py:49-54`), so a reachable Neo4j is used even with the flag off.
- (b) SQLite `GET /api/graph?limit=250` (`db.py:837-893`) returns insertion order: 148 Parameters, 12 StatusCodes, 7 Endpoints. Neo4j overview: LOD-0 types only, 104 nodes / 36 edges (all HAS_RESOURCE), 45 isolated (every Scope, AuthContext, SdkPackage).
- (c) "Find node…" filters loaded nodes only (`:353-366`); no server-side graph search.
- (d) "Open in graph" sets `?focus=`, but `focus()` no-ops for undrawn nodes (`GraphCanvas.tsx:149-157`); inspector and canvas disagree. F-H7 still open.
- (e) Every change does `cy.elements().remove()` + add + animated fcose (`GraphCanvas.tsx:263-272`): positions lost; expand 6.4–8 s, long tasks to 661 ms.
- (f) Load to idle 13.5 s (sequential `/api/ontology` → overview 503 ≈2.9 s → fallback).
- (g) Inspector shows raw props (pagerank 0, JSON) and polluted neighbours (`201Created`, `404Not`); no Open note / Show changes / Expand by relation.
- (h) Filter-tree counts are sample counts (`Changelog (0)`, `ExternalRef (0)`) shown as if global.
- (i) Legend covers ~1/5 of the canvas; toolbar wraps to 2 rows at 1440 px.

**Impact:** New users see unlabeled dots and a warning about something they never enabled, and can't get from endpoint X to its relationships.

**Root cause:** Canvas-first, global-overview-first design; flags ignored on this page; no semantic ordering.

**Fix:**
- Gate all Neo4j UI and endpoints on `features.neo4j`.
- Default **API map**: APIs sized by endpoint count, aggregated edges = shared scopes + cross-refs, drill into Resource → Endpoints.
- `/api/graph/search` with "add to canvas"; on `?focus=` fetch entity + 1-hop and add before focusing.
- Incremental layout: lock existing nodes, lay out new ones only (`fcose` `fixedNodeConstraint`, or `layout` on `added.union(neighbors)`).
- React Query caching + `data_changed` invalidation.
- Inspector: Open note, Open diff, Open portal, Expand by relation type, Pin/Hide.
- Legend collapsed by default; single-row toolbar + overflow menu.

**Verify:** Playwright: no Neo4j wording with feature_neo4j off; "Open in graph" shows the node centred; expand preserves positions (bounding boxes); load to idle < 3 s on the real DB.

## Medium

### GRAPH-8 [Medium] Search returns ≤ 1 page and drops pages when entities fill the limit; noisy, unranked entity FTS
- **Evidence:** `db.py:995-1020` `ent_cap = min(cap, 60)` → `page_cap = max(1, min(cap - ent_cap, 40))` = 1 for every UI limit (palette 12 `AppShell.tsx:105`, Search 50 `SearchPage.tsx:37`), then `out[:cap]`. FTS body `substr(props_json,1,8000)` (`db.py:628-633`), no `ORDER BY bm25`. No note links (`SearchPage.tsx:164,194`); doc 12 §101 merge not done.
- **Fix:** Interleaved groups: notes/pages first (`note_fts` or titles), then entities by `bm25(entity_fts)`; curated FTS body (label, display_name, description, method, path, scope values); every hit links `/vault/<note_path>` + "Show in graph"; hide empty labels.
- **Verify:** Mixed-corpus API test: pages appear when ≥ limit entities match; exact title ranks first.

### GRAPH-9 [Medium] Exports are invalid or lossy and served stale
- **Evidence:** Cypher `SET n += {"method": "POST", …}` → `CypherSyntaxError` (`ontology/export.py:62-71`; B-H9 still open though P5 says fixed); label-less edge `MATCH` (165,490 stmts × 66,898-node scans), no constraint header. JSON-LD: **no edges**, prefix-only `@context` (66,898 triples). Turtle: no props (299,286 triples). GraphML `nx.DiGraph` drops 1,425 parallel edges. `GET /api/export/{fmt}` serves files without freshness check and enqueues a job as a side effect (`system_router.py:138-163`).
- **Fix:** Cypher: literal serializer with backtick keys, `MATCH (a:Entity {id:…})`, constraint header, batched `UNWIND` (or neo4j-admin CSV). JSON-LD `@vocab` + IRI-valued edges; Turtle scalar props; GraphML `MultiDiGraph`. Stamp `graph_build_id`, invalidate on rebuild; `POST /api/jobs {kind:"export"}` + `GET /api/artifacts/{job_id}` (doc 11 §8).
- **Verify:** Round-trips: Cypher parses (testcontainer or grammar lint); JSON-LD edge triples = edge count; GraphML edges = 165,490.

### GRAPH-10 [Medium] Graph deps are hard core deps; plugin boundary is cosmetic; graph API missing from OpenAPI
- **Evidence:** Core deps include `neo4j`, `networkx`, `numpy`, `rdflib`; with them blocked, `tas_sync.cli`, `web.app`, `web.jobs`, `config_router` fail on networkx (`cli.py:11-12`, `web/jobs.py:9-10`, `config_router.py:15`; `run`/`sync_service` fine). `plugins/graph/plugin.py` is a 13-line shim; routers register in `_lifespan` (`web/app.py:36`) → 0 `/api/graph*` paths in `web/openapi.json`, hand-typed payloads (`GraphExplorerPage.tsx:63-75`). R8 exit unmet.
- **Fix:** Move `ontology/` + `graph/` under `tas_sync.plugins.graph`; lazy imports behind `graph_enabled()`; CLI `graph` sub-app only if the extra imports; job-kind registry. Extras `graph = [networkx, rdflib]`, `neo4j = [neo4j]`. Register routers at app construction (feature-gated). CI core-only install + route smoke.
- **Verify:** `pip install .` (no extras) → `tas-sync --help`, `serve` smoke, pytest core marker.

### GRAPH-11 [Medium → High for distribution] Compose Neo4j: Enterprise licence auto-accepted, exposed ports, default password, mandatory dependency
- **Evidence (spot-checked ✓):** `docker/docker-compose.yml:2-13` `image: neo4j:5-enterprise` (floating), `NEO4J_ACCEPT_LICENSE_AGREEMENT: "yes"`, `NEO4J_AUTH: neo4j/${TAS_NEO4J_PASSWORD:-changeme}`, `7474:7474`/`7687:7687` on all interfaces, `NEO4J_PLUGINS: '["apoc"]'`; `depends_on: [neo4j]` for `tas-sync` and `dashboard` (`:33-34`, `:56-57`) while `feature_neo4j=False` by default (`config.py:86`; line 87 at this commit). Live instance 5.26.31 enterprise; ~1–2 GB RAM per `docker compose up`.
- **Edition facts:** compose pulls the Enterprise image and pre-accepts its licence on the user's behalf. All features used (unique constraints, full-text index, `shortestPath`, single DB, APOC core) exist in Community; the only Enterprise-only item this audit mentions is the optional RBAC `reader` user (GRAPH-4), which has a Community alternative. Licence entitlement for the Enterprise image must be confirmed with the appropriate internal team.
- **Fix:** `neo4j:5-community` (pinned digest) under `profiles: ["graph"]`; bind `127.0.0.1:`; `${TAS_NEO4J_PASSWORD:?TAS_NEO4J_PASSWORD required}`; APOC off by default; drop `depends_on` from core services; Enterprise as documented opt-in.
- **Verify:** `docker compose up` starts no Neo4j; `--profile graph` starts Community and the app connects.

### GRAPH-12 [Medium] Ineffective/unbounded limits and costly health probes in graph APIs
- **Evidence:** `expand_neighborhood` `LIMIT` after `collect()` (`neo4j_store.py:320-327`): `403Forbidden` returns 1,281 nodes for a 120 request. SQLite `expand_graph_subgraph` (`db.py:894-947`) multi-hop DFS, one connection per node; one endpoint pulled 62 others via StatusCode hubs in 2.1–2.3 s. `/neighborhood`, `/path` Neo4j-only and unused; `/api/graph?limit=100000` → 500. `neo4j_health()` (2 queries incl. `count(n)`, `neo4j_store.py:203-217`) on every call adds ≈2–3 s when down.
- **Fix:** One-query 1-hop CTE with per-relation caps and **hub suppression** (StatusCode/Schema/AuthContext on request); return `truncated` + counts by type; `Query(ge=1, le=2000)`; cache health ~10 s; delete/bound `/neighborhood`; path ("How are X and Y related?") in inspector only if kept.
- **Verify:** Hub expand ≤ requested nodes with `truncated: true`; SQLite expand < 200 ms on the real DB.

### GRAPH-13 [Medium] Neo4j property model unusable for Cypher users
- **Evidence:** `keys(e)` = `[id, caption, props, sync_generation, page_key, pagerank, degree]`; domain props are one JSON string (`neo4j_store.py:101,114-117`). `WHERE e.method='POST'` → 0 + "property does not exist" warning; workaround `e.props CONTAINS '"method": "POST"'` (388). 2 shipped examples (`CypherPage.tsx:25-34`), one returns zeros.
- **Fix:** Real scalar props (lists → arrays, nested → JSON strings) incl. `source_id`, `note_path`, `portal_url`, `method`, `path`; index `method`, `path`, `value`, `source_id`; 10–15 question-driven examples (endpoints by scope, scope set for endpoints, endpoints touching resource X, changed endpoints in run N, SDK wrappers).
- **Verify:** Examples return non-empty results on the golden-corpus mirror.

### GRAPH-14 [Medium] Change history in the graph is shallow and the graph's staleness is invisible
- **Evidence:** `_wire_change_edges` (`project.py:425-452`) `ORDER BY id DESC LIMIT 2000` over v1 `changes` → 3 SyncRuns, all 2,000 CHANGED_IN `change_type='page'`; no v2 severity/event/path. `replace_graph` sets `last_changed=now` for all (`db.py:589-606`); `app_state` stores only `ontology_version`; `graph_rebuild_after_run=false`; "rebuild_needed" compares ontology versions only (`system_router.py:31-41`).
- **Fix:** Project v2 change items (`last_change_run`, `last_change_severity`, `changed_paths[]`); keep windowed SyncRuns; store `graph_built_at`/`graph_built_from_run`, show "Graph is N runs behind — Rebuild"; auto-rebuild after sync (≈50 s) or incremental per `page_id`.
- **Verify:** After a sync with changes: severity badge in inspector; banner when build run < latest run.

### GRAPH-15 [Medium] Cross-reference and SDK resolution gaps; wrong fuzzy links; endpoint collisions
- **Evidence:** 7,845 unresolved refs (6,181 dx-sdk-beta `FDXSDK` vs `autodesk-dataexchange` paths → 2,257 internal ExternalRefs). Absolute portal URLs never resolved (`project.py:399-403`; 42 of 50 would). Ancestor fallback (`project.py:28-38`) mislinks 1,113. No WRAPS/DEPRECATES/HAS_RELEASE/Release. 6 data_v2 `/commands` pages share one Endpoint key (api+method+URL).
- **Fix:** Per-source TOC alias map (or suffix index on last 2–3 segments); resolve absolute URLs; drop fuzzy fallback or mark `approximate`; project SDK-tracker releases; `WRAPS` from aps-sdk-openapi operationIds ↔ method+path; key endpoints by `page_id`.
- **Verify:** Unresolved internal refs < 5 %; dx-sdk-beta class-to-class REFERENCES exist.

## Low

| ID | Title | Evidence | Fix | Effort | Verify |
|---|---|---|---|---|---|
| GRAPH-16 | Ontology is a colour/name registry, not an extensible schema | All `NodeType.props` empty → `props: []` (`schema.py:31-178,204-231`); `caption_prop`/`icon`/`searchable` unused; `*` edge wildcards; Ontology page lists node types only (`OntologyPage.tsx`, F-M4 open); SQLite meta-graph 0 edges (`graph_router.py:136-151`) | Declare props/types; generate JSON Schema + docs; `searchable` drives FTS; type diagram from `EDGE_TYPES` + `GROUP BY (src type, edge type, dst type)` counts | S–M | Ontology page shows types, props, edges with counts in SQLite mode |
| GRAPH-17 | Frontend structure & accessibility | `GraphCanvas` `role="img"`, no keyboard traversal; node-only, unpaginated table; `GraphExplorerPage.tsx` (683 LOC) manual `useState` fetching, no cache/invalidation/abort (`:151-159`); `expandSelection` no try/catch (`:233-251`); `setParams({focus})` drops params, pushes history (`:198`); `/graph`, `/cypher`, `/ontology` ungated (`App.tsx:51-56`) | Relationship list alternative; `aria-live`; arrow-key neighbour nav; React Query + toasts; `replace: true`; route guards | M | axe on `/graph`; keyboard-only neighbour traversal |
| GRAPH-18 | Neo4j push/lifecycle and gating details | `rebuild_graph(push_neo4j=None)` uses `neo4j_auto_sync` (default True) without `feature_neo4j` (`project.py:522-536`; `web/jobs.py:123`); `neo4j_sync` allowed when graph on (`features.py:35-42`); full push each time, unbatched prune (`neo4j_store.py:181-192`); password in driver cache key, old drivers not closed (`:17-28`), no shutdown close | Gate on `neo4j_enabled()`; push changed `page_id`s by generation; `CALL { … } IN TRANSACTIONS`; close old driver and on shutdown | S | feature_neo4j off → rebuild logs "Neo4j disabled", no connection attempts |

## Recommendation: what the graph feature should become

**Positioning: an API relationship & impact layer**, not a generic ontology hairball, built around the questions APS developers ask: *Which scopes do these endpoints need? Where does `projectId` come from? What references this page? What broke this week and what does it affect? Which SDK method wraps this endpoint?* SQLite-first.

1. **Relationships in the vault (core, biggest value).** Relationships section, frontmatter `scopes`/`auth`/`resource`/`related`, optional Scope/Resource entity notes; backfill `note_index`/`note_links` so Obsidian Graph, Backlinks, Dataview, Bases and the Links view work (GRAPH-6).
2. **Question-driven Explore (plugin, SQLite-first).**
   - **Seeded canvas** from search, a note or a change (never a global sample): 1-hop expansion with hub suppression, incremental layout, ≤ 300-node guard, inspector actions (Open note · Open diff · Open portal · Expand by relation · Pin/Hide).
   - **Lenses** (tables/heatmaps beat canvases): *Scope matrix* (endpoints × scopes by API); *Scope calculator* (endpoints → minimal scopes + auth context); *Resource map* (API → resource → endpoints treemap); *Reference graph* (most-referenced, broken refs); *SDK ↔ REST*; *Change impact* (entities changed in a run window by severity, plus their referrers).
   - **Default landing:** aggregated API map + lens picker + search box.
3. **Typed question API** `/api/graph/q/{question}` on SQLite CTEs: one backend for lenses, CLI (`tas-sync graph ask scope-for --endpoint …`), digests ("Impacted docs") and **MCP tools**.
4. **Neo4j as optional power-user mirror:** Community image under a compose profile, real properties, fixed serialization/timeouts, allowlisted console, question-driven examples; no Enterprise default; consider dropping APOC.
5. **Quality first:** normalisation + vocabulary snapshot test, `page_id`/documents projection, build metadata, auto-rebuild after sync, round-trip-tested exports.

## Strengths to keep
- Deterministic content-addressed ids (`entity_id`/`edge_id` = sha of natural key): idempotent rebuilds, stable Neo4j `MERGE`.
- `replace_graph` reloads in one transaction, preserves `first_seen`; 0 dangling edges, 0 orphans.
- Neo4j push: keyset pagination, `:Entity`-label MATCH, generation prune, cached driver no longer closed (R0 fix, tested).
- `execute_read` blocks graph writes; R0 driver-reuse fix and test hold.
- SQLite fallback works without Neo4j; flags gate routers and nav.
- Cytoscape adapter: init-once, theme-token stylesheet with live switching, cursor-anchored zoom, persisted prefs, focus mode, table alternative, lazy 171 KB-gzip chunk; NVL gone from the bundle.
- Central ontology registry (category, colour) shared by API and UI; `ONTOLOGY_VERSION` tracked.

## Planned but not implemented
| Ref | Commitment | Status |
|---|---|---|
| 11 §12 | Projection keyed by `page_id` | ❌ still `page_key`/snapshots (GRAPH-1) |
| 11 §12 | Vault-native link graph powers backlinks + Links view | ⚠️ code exists; 5 rows, no backfill (GRAPH-6) |
| 11 §12 / R8 exit | Core runs with `features.graph=false`, no graph deps | ❌ CLI/web import networkx (GRAPH-10) |
| 11 §12 | Typed `503 neo4j_unavailable` | ⚠️ string detail; 45 s retry; ClientError → 500 (GRAPH-3) |
| 11 §8 | Replace side-effecting `GET /api/export/{fmt}` with job + artifact | ❌ (GRAPH-9) |
| 11 §1.6 | Typed Pydantic responses → OpenAPI → TS | ❌ graph routes untyped, absent from `openapi.json` |
| 12 §101 | Search merged into Vault search; entity search inside Graph | ❌ separate, entity-heavy, no note links, no in-graph search (GRAPH-7/8) |
| 12 §103 | Neo4j parts hidden when `features.neo4j=false` | ⚠️ nav yes; Graph banner/buttons/endpoints no (GRAPH-7) |
| 12 §126 | Links view canvas or list | ⚠️ raw path table, empty |
| 16 §149 | Large-graph guard + keyboard list alternative | ⚠️ Neo4j expand cap ineffective; table lacks relations |
| 01 B-H9 | Valid Cypher export | ❌ still a syntax error (marked fixed in P5) |
| 01 B-M6 | `pagerank` written and used for ordering | ⚠️ always 0 (GRAPH-2) |
| 01 B-H1 | Read-only Neo4j user, query timeout | ❌ admin user; timeout ineffective (GRAPH-4) |
| 01 F-H7 | `?focus=` highlighted/centred | ❌ only if already drawn |
| 01 F-M4 | Ontology page shows edge types/properties | ❌ |
| schema.py | WRAPS, DEPRECATES, HAS_RELEASE, Release | ❌ declared, never produced |

## Enhancement opportunities (ranked)
| # | Idea | Why | Effort |
|---|---|---|---|
| 1 | **Change impact analysis:** breaking change → affected endpoints, SDK classes, referencing guides; per-run "blast radius" view + digest section | Joins diffs and relationships | M |
| 2 | **Vault relationship emission + entity notes** (Scopes, Resources, Auth), Dataview/Bases-ready | Relationships inside Obsidian | M–L |
| 3 | **Scope matrix + calculator** (endpoints → minimal scopes, auth context, 2- vs 3-legged) | Daily pain; 1,369 REQUIRES_SCOPE already exist | S–M |
| 4 | **ID provenance graph:** path/query params (`projectId`, `hubId`, `containerId`) ↔ other endpoints' response fields → "call Y before X" chains (hub → project → folder → item → version) | Novel, practical; from existing Parameter data | M |
| 5 | **Graph-backed MCP tools** (`find_endpoints(scope)`, `impact(entity)`, `what_changed(since, severity)`, `related(page_id)`) citing notes/portal | Agent-usable KB; reuses question API | M |
| 6 | **Change heatmap + run scrubber** on the API map | Where APS is changing | S–M |
| 7 | **SDK ↔ REST mapping** from aps-sdk-openapi operationIds → WRAPS + "SDK method" line in notes | Top question; feeds notes | M |
| 8 | **Docs-quality lint:** endpoints without scopes (118/1,295), undocumented params, 7,845 unresolved links, orphan guides → report + dashboard card | Cheap; useful to doc owners | S |
| 9 | **Obsidian Canvas export** (`.canvas`) per API or lens | Native visual, zero runtime | S |
| 10 | **Similarity & migration edges** (TF-IDF/local embeddings): ACC ↔ BIM 360, v1 → v2, "deprecated, use X" → DEPRECATES | Migrations; optional | M–L |
| 11 | **Saved views / deep links** (seed + lens + filters in URL), shareable subgraph exports | Repeatable analyses | S |
| 12 | **Incremental projection** per changed `page_id` + Neo4j delta push | Fresh after every sync | M |

## Cross-scope notes
- **Pipeline:** 3,469 glued status codes in stored `documents`/`snapshots` → PARSER_VERSION/reparse gating broken; TOC display names HTML-escaped (`Lookup&lt;T&gt; class`), affecting note titles.
- **Vault:** `vault_manifest` and `note_index` have only 5 rows (no backfill for pre-R2 notes).
- **Ops:** `python-dotenv could not parse statement starting at line 31` on every CLI start (repo `.env`); Artifakt font 404s on every page load.
