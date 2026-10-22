# Findings — Pipeline & data fidelity

> Source: v3 audit, 2026-10-21/22, commit a7645a7 (branch feat/graph-update).
> **Partial audit.** The pipeline audit was cut short by a usage limit before it wrote its report. These findings come from its saved probe scripts and outputs (re-run read-only on a snapshot of the real DB on 2026-10-22). They also use the 26 live TOCs it fetched on 2026-10-21 and code reading. Items marked *(to verify)* need a focused re-check before implementation. Resiliency/performance measurement (task 6) and OpenAPI coverage (task 8) were not completed; see [research-landscape.md](research-landscape.md) for OpenAPI coverage.

## Summary

- **The only recovery path is unsafe.** `reparse` on a sandbox copy of the real DB ran 34.5 min, forked 560 page identities, doubled version rows, recorded 56.6k tool-origin changes, left its run in `running` forever, and grew the DB from 324 MB to 474 MB (PIPE-1).
- **Stored data is lossy.** 4,553 of the latest snapshots have empty prose, so clean notes can only be rebuilt from raw HTML. The raw store is intact: 6,124 distinct hashes (PIPE-2; see also VAULT-3).
- **Page identity is unstable.** It depends on TOC order and is keyed by `cdn_source`, so pages flip identity between versions and duplicates get order-dependent `@N` suffixes (PIPE-3).
- **The diff engine misses real changes and invents fake ones.** SDK member removals aren't detected (3,582 SDK class pages). Whitespace-only prose edits, required *response* fields and sample insertions produce false or noisy items (PIPE-4).
- **Semantic change history has never worked on real data.** All 7,442 stored changes are legacy page-level rows: "Breaking 0, Categories 1" (PIPE-5).
- **The current renderer still produces Obsidian-broken notes:**
  - 4,464 notes with root-relative `/en/docs/…` links;
  - 833 relative images;
  - 1,397 duplicate H1 headings;
  - 2,199 invalid tags;
  - 59 of 83 wikilinks unresolved (PIPE-6).
- **Upstream renames silently move folders.** Four APIs changed their TOC titles, ACC's TOC is now titled "Forma APIs", and vault folders derive from those titles (PIPE-7).
- **One failing TOC fails the whole run** and blocks vault updates for every source (PIPE-8).

## Index

| ID | Severity | Title | Effort | Verified |
|----|----------|-------|--------|----------|
| PIPE-1 | Critical | `reparse` forks identities, floods changes, never finishes its run | M | ✓ probe log |
| PIPE-2 | Critical | Stored snapshots/documents are lossy; recovery requires raw re-parse | M (with PIPE-1) | ✓ re-run |
| PIPE-3 | High | Page identity depends on TOC order and `cdn_source` | M | ✓ code + probe |
| PIPE-4 | High | Diff engine false negatives and false positives | L | ✓ probe re-run |
| PIPE-5 | High | No semantic change has ever been recorded on real data | M | ✓ DB |
| PIPE-6 | High | Renderer link, image, heading and tag fidelity for Obsidian | M | ✓ scan |
| PIPE-7 | High | Upstream title drift renames vault folders and stale `sources.yaml` titles | M | ✓ live TOCs |
| PIPE-8 | Medium | Any TOC failure fails the run for all sources | S–M | ✓ code |
| PIPE-9 | Medium | Snapshot and index bloat; no compaction | S–M | ✓ re-run |
| PIPE-10 | Medium | Vault is stale relative to live TOCs, and health hides it | S | ✓ live TOCs |
| PIPE-11 | Medium | SDK tracking produces no notes; failures recorded as success | M | partial *(to verify)* |
| PIPE-12 | Low | Progress totals and phase labels don't match the work | S | ✓ code + UX log |
| PIPE-13 | Low | Legacy modules and duplicates (`run.py`, `reparse.py`, `vault/emit.py` staging, `build/lib`) | S | ✓ tree |

## Critical and High

### PIPE-1 [Critical] `reparse` forks identities, floods changes, never finishes its run

**Evidence:** reparse probe on a sandbox copy of the real DB (the probe's before/after counters):

| Metric | Before | After |
|--------|-------:|------:|
| `page_registry` rows | 6,294 | 7,442 (+560 `@n` suffixed ids) |
| `page_versions` | 6,521 | 13,963 |
| `snapshots` | 14,234 | 21,676 |
| `changes` | 7,442 | 64,012 (top: `+ prose section #root` ×4,786, `#see-also` ×2,183, …) |
| Latest snapshots with empty prose | 4,553 | 9 |
| DB size | 324 MB | 474 MB |
| Run status | — | run 14 left `running` |

Wall time was 34.5 min. The log shows hundreds of `Duplicate page_id base … using …@1` warnings.

**Impact:** the documented fix for empty notes (reparse, then render) corrupts identity, buries the Changes view under about 57k tool-noise items, and leaves a zombie run. It must not be run on the real DB in its current form.

**Root cause:**
- Reparse iterates every `pages` / registry row, including 1,148 stale `page_key` rows from earlier CDN slugs, and assigns ids through `assign_page_ids` (see PIPE-3). Stale rows collide with current ones and get `@n` suffixes.
- Every re-derived document is diffed and recorded individually.
- The run isn't closed in a `finally` block.

**Fix (`pipeline/reparse.py`, `identity/page_id.py`):**
1. Iterate **current pages by `page_id`** (one per TOC leaf from the latest discovery); ignore stale `page_key` rows.
2. Pick the raw HTML for each page's latest fetch.
3. Create a version only when the normalized hash changes.
4. Record tool-origin changes as **one summary item per page** (`origin=tool`, `category=format`). Hide them by default in the UI.
5. `finish_run` in `finally`; batch commits; progress reporting.
6. Add a `--dry-run` that reports counts.

**Verify:** golden test — reparse twice on a fixture DB produces 0 new ids and 0 versions the second time, and the run ends `success`. Also a real-copy rehearsal with the expected counts recorded in the PR.

### PIPE-2 [Critical] Stored snapshots and documents are lossy; recovery requires raw re-parse

**Evidence:**
- 4,553 latest snapshots have empty `prose_markdown`.
- 4,068 of 6,294 stored v2 renders are empty (VAULT-3).
- The real vault has 4,406 empty bodies.
- `data/raw/` holds 6,124 distinct content hashes (89 MB). After the probe's re-parse, empty-prose snapshots dropped to 9, and a re-render had 1 empty body in 6,294.

**Impact:** about 70% of notes are empty, and there is no way to fix them from the DB alone.

**Fix:** the repair path in [21 §5.2–5.3](../21-target-architecture.md#5-finishing-the-v2-data-model-prerequisite-for-everything-else). That is: fixed reparse (PIPE-1) → documents with full `body_md` → render → vault adopt dry-run → adopt. `documents.model_json` must store the complete `Document` from then on (INV-1).

**Verify:** after migration on a real-DB copy, notes with an empty generated body are ≤ 0.5% and every one is explained (genuinely empty upstream pages are listed).

### PIPE-3 [High] Page identity depends on TOC order and `cdn_source`

**Evidence:**
- `identity/page_id.py:28-40`: `assign_page_ids` returns `cdn_source → page_id` and suffixes duplicates `@N` in iteration order.
- `pipeline/sync_service.py` uses `page_id_by_cdn.get(p.cdn_source)`.
- In the norm-diff probe, field-guide pages present under both `acc_v1` and `bim360_v1` have two versions that differ **only** in the `page_id` frontmatter line (`acc_v1:acc/overview/field-guide/...` ↔ `bim360_v1:bim360/...`).
- `pages` has 7,442 rows vs 6,294 registry rows (1,148 stale; GRAPH-1).

**Impact:** phantom versions and changes. Upstream inserting a same-named page earlier in a TOC shifts the `@N` suffixes of other pages, which renames their identity (backlinks, history and user notes attach to the wrong page).

**Fix:**
- `page_id = {source_id}:{normalized url_path chain}`. It must never depend on `cdn_source` or iteration order.
- True duplicates (same chain within one source) get a stable disambiguator from the TOC node's own `source` basename, not from position.
- The `cdn_source` map becomes `(source_id, url chain)`-keyed.
- Migration merges stale rows into their current `page_id` (doc 11 §13 step 2).

**Verify:** property test — shuffling TOC sibling order yields identical ids; inserting a duplicate leaves existing ids unchanged; INV-6 golden test (slug change ⇒ 0 changes).

### PIPE-4 [High] Diff engine false negatives and false positives

**Evidence:** table-driven probe on the real `acc_v1:…/assets-assets-batch-create-POST-v2` model (`diff/engine.py`):

| Edit | Expected | Got |
|------|----------|-----|
| Remove response field | 1 breaking | ✓ 1 breaking |
| Retype response field | 1 breaking | ✓ 1 breaking |
| Add optional request field | 1 additive | ✓ 1 additive |
| Drop scope | 1 (doc 11: additive) | ✓ 1 additive |
| Add **required response** field | additive (more response data is non-breaking) | ✗ **breaking** |
| Status-code description change | 1 docs | ✗ **0 items** |
| Deprecation added to description | deprecation flagged | ~ generic "description updated" |
| Insert one sample at index 0 | 1 added | ✗ **3 items** (positional) |
| Remove SDK member | 1 breaking | ✗ **0 items** (SDK members never diffed; 3,582 SDK class pages) |
| Whitespace-only prose change | 0 | ✗ 1 prose change |

**Impact:** users miss real breaking changes in SDK references and get noise elsewhere, so trust in "what changed" erodes.

**Fix:**
- Diff on the `Operation` model ([21 §4](../21-target-architecture.md#4-canonical-document-model)) with keyed collections. Samples are keyed by (kind, language, normalized-content hash), not position.
- Separate request vs response severity rules, aligned with oasdiff rule IDs and AIP-180.
- An SDK member diff (added / removed / signature changed).
- A status-code description diff.
- Whitespace and Markdown normalization before prose section hashing.
- Deprecation detection (`deprecated` flag, or a "deprecated" keyword in the description) produces its own `deprecation` event.

**Verify:** promote the probe into `tests/test_diff_rules.py` with every row above as a case; all pass.

### PIPE-5 [High] No semantic change has ever been recorded on real data

**Evidence:**
- The `changes` table has 7,442 rows, all legacy page-level rows.
- The Changes UI shows "Breaking 0 · Categories 1".
- Filtering by `endpoint` shows "No changes in this interval — run a second sync to see diffs" even though 13 runs exist.
- Diffs compare against `latest_snapshot(page_key)` (`pipeline/page.py`). Snapshots were lossy (PIPE-2), and 304 responses never re-diff.

**Impact:** severity, category, breaking alerts, digests and notifications are unproven on real data.

**Fix:**
- Diff from `page_versions` by `page_id` ([21 §5.1](../21-target-architecture.md#51-identity-cut-over)).
- After the repair migration, seed a **baseline** version per page (`origin=tool`, hidden).
- Add a "history starts here" marker in the UI, so the first real upstream change shows correctly.
- Replace the empty-state copy with an accurate one ("No changes since baseline on <date>").

**Verify:** golden scenario — baseline, then a fixture page edit (remove a response field), then a sync produces exactly one breaking `endpoint` change visible via `/api/v1/changes?severity=breaking`.

### PIPE-6 [High] Renderer link, image, heading and tag fidelity for Obsidian

**Evidence:** scan of a full re-render with current code (6,294 notes):

| Issue | Count |
|-------|------:|
| root-relative `/en/docs/…` links | 4,464 |
| duplicate H1 | 1,397 |
| relative images | 833 |
| relative links | 759 |
| wikilinks unresolved / total | 59 / 83 |
| invalid tags (e.g. `aps/dx-sdk-beta_v7.2.0`) | 2,199 |
| table cell-count mismatches | 39 |
| raw angle brackets outside code | 32 |

Breakdown by kind: sdk_class 3,582 · http_reference 1,300 · guide 1,281 · changelog 76 · sdk_enum 34 · sdk_namespace 16 · graphql_type 5.

TOC titles are HTML-escaped (`Lookup&lt;T&gt; class`; GRAPH audit).

**Impact:** most cross-references are dead in Obsidian, images don't load, tags are ignored, and the "relationships, references" intent fails at the note level.

**Fix:** a link rewriter in the Obsidian dialect renderer ([21 §7](../21-target-architecture.md#7-outputs-the-sink-contract)):
- A portal path with a known `page_id` becomes `[[note path|text]]`; otherwise an absolute portal URL.
- Relative images become absolute CDN URLs (D2), or `_Assets/` when download is enabled.
- Single H1.
- A safe tag slug (`[a-z0-9/_-]`, dots → `-`).
- `html.unescape` on all TOC strings.
- Cell escaping for `<…>`.

**Verify:** golden vault plus a scan gate in CI: 0 root-relative links, 0 relative images, 0 invalid tags, unresolved wikilinks ≤ 1%, duplicate H1 = 0.

### PIPE-7 [High] Upstream title drift renames vault folders; `sources.yaml` titles stale

**Evidence:** live TOCs 2026-10-21 vs `config/sources.yaml`:

| Source | sources.yaml | Live TOC `api_name` |
|--------|--------------|---------------------|
| `acc_v1` | Autodesk Construction Cloud APIs | **Forma APIs** |
| `forma_v1` | Forma API (Beta) | Forma Site Design API (Beta) |
| `oauth_v2` | Authentication API | Authentication (OAuth) |
| `buildingconnected_v2` | BuildingConnected and TradeTapp APIs | BuildingConnected & TradeTapp APIs |

Note paths are `APS/{api_title}/…` with `api_title` taken from the TOC (`discovery/toc.py parse_toc_meta`). The golden fixtures still use "Autodesk Construction Cloud APIs".

**Impact:**
- A rename upstream relocates hundreds to thousands of notes, breaking user links and bookmarks. It can also mix old and new folders, which is worse with VAULT-1 skip logic.
- Two APIs could map to confusingly similar folders ("Forma APIs" vs "Forma Site Design API").

**Fix:**
- The vault folder name is a **pinned display title** per source: set at add time and stored in `sources.yaml`.
- Upstream title changes are recorded as `renamed` source events, shown in the UI with a "rename folder" action (moves with link rewriting and aliases). They never happen implicitly.
- Refresh `sources.yaml` titles from the catalogue on user confirmation.

**Verify:** golden scenario — the TOC title changes between runs ⇒ 0 moves, 1 `source.renamed` event; the explicit rename action moves notes and keeps backlinks resolving.

## Medium

### PIPE-8 [Medium] Any TOC failure fails the run for all sources

- **Evidence:** `pipeline/sync_service.py`: `if discovery_failures: status = "failed"`, and `may_swap` requires `not discovery_failures`. The Overview shows two recent runs `FAILED` with 0 and 890 pages processed but nothing applied.
- **Fix:** per-source outcomes. A failed source keeps its notes unchanged, and the others apply (INV-7). The run ends `partial` and lists the failed sources.
- **Verify:** golden test with one TOC returning 503 ⇒ the other sources' notes are updated and the run is `partial`.

### PIPE-9 [Medium] Snapshot and index bloat; no compaction

- **Evidence:**
  - Snapshots: 14,234 rows (1,151 keys ×1, 5,790 ×2, 501 ×3), with 6,792 duplicate (page_key, content_hash) rows.
  - JSON payloads: snapshots `model_json` 65.6 MB, documents `model_json` 54.4 MB, `page_versions.markdown` 23.7 MB.
  - Entity FTS: 59.8 MB; entities props: 17.7 MB.
  - 2,696 free pages; no `dbstat` and no VACUUM.
- **Fix:** stop writing `snapshots` (§5.1 cut-over), drop the table after migration verification, enforce the retention policy, run a weekly `VACUUM`/`ANALYZE`, and add a DB size report in Settings → Maintenance.
- **Verify:** post-migration DB ≤ 200 MB on the real copy; size report shown.

### PIPE-10 [Medium] Vault is stale relative to live TOCs, and health hides it

- **Evidence:**
  - The live TOCs have 6,322 leaves.
  - The store is missing pages: `vaultdataapi_v2` 108 stored vs 132 live, `buildingconnected_v2` 190 vs 193, `parameters_v1` 45 vs 46.
  - The last success was 5 days earlier, yet the Overview shows **HEALTHY** with "Success ratio: 4%" (UX audit).
- **Fix:** a staleness metric per source (live TOC leaf count vs stored, age of last success), driving health status and the staleness alarm ([24 §4](../24-production-readiness.md#4-observability)). Use probe jobs (IDEA-11) to detect new pages cheaply.
- **Verify:** fixture with a TOC that gains a page ⇒ status "1 new page pending" within one probe interval.

### PIPE-11 [Medium] SDK tracking produces no notes; failures recorded as success *(to verify)*

- **Evidence:**
  - `sync_service.py` catches SDK exceptions into `stats.errors`, but the status logic ignores them. The quality-ops audit cross-reference says SDK failures leave the run `success`.
  - No `APS/_SDKs/` notes exist.
  - The GitHub token is sent to the npm registry (SEC-12).
- **Fix:** replace `sdk/tracker.py` with `packages` + `feed` adapters (IDEA-6): releases feeds, deps.dev, package → API mapping, `package_release` documents and notes. SDK failure ⇒ `partial`.
- **Verify:** fixture transport tests; the digest SDK section renders from documents.

## Low

| ID | Title | Fix |
|----|-------|-----|
| PIPE-12 | The discover phase total uses all enabled sources ("Discover sources 0/26" during a one-source sync); the UI shows a "Parse & render" phase the backend never emits (FE-7) | Totals from the filtered source list; one shared phase enum |
| PIPE-13 | Legacy/duplicate modules: `run.py`, `reparse.py` shims, `vault/emit.py` staging/swap, tracked `build/lib/` copy | Remove after the [21 §15](../21-target-architecture.md#15-migration-order-strangler-each-step-shippable) steps 4–5 |

## Strengths to keep

- The content-addressed raw HTML store is complete and is what makes full recovery possible.
- CDN TOC discovery matches APS's own agent guidance; the 26 live TOCs parsed cleanly.
- HTTP reference structure (method, URL, scopes, nested body and response fields, samples) is captured well. Remove/retype/additive request rules already work.
- Conditional GET (ETag/Last-Modified) and bounded concurrency are in place.

## Not completed in this audit

- Resiliency measurements (Retry-After, timeouts, disk full, kill mid-run) and full-sync duration modelling. Partial data: real runs take 24–29 min for a full sync (Overview).
- Live page-level drift comparison (only TOCs were compared).
- OpenAPI spec coverage vs synced endpoints (see research: 7 areas in `aps-sdk-openapi`).
