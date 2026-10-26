# Findings — Vault & Obsidian compatibility

> Source: v3 audit, 2026-10-21, commit a7645a7 (branch feat/graph-update). Evidence from sandbox copies of the real vault and DB; file:line refer to that commit.

**Scope:** `vault/**`, `web/routers/vault_router.py`, `links_router.py`, `web/vault_paths.py`, `path_safety.py`, `render/` (note format), `vault-templates/**`, migration 003, the real `vault/` (6,328 notes) and a read-only snapshot of `data/state.db`.

**Method:** code read, DB and vault forensics, and sandbox probes. The probes use the golden corpus via `tests/helpers/corpus_transport.py` + `httpx.MockTransport`, with all `TAS_*` dirs pointed at a sandbox. `probe_*` names are evidence labels only; the scripts are not in the repo.

## Summary

- **The real vault has never received v2 output.** Only 5 of 6,322 `APS/` notes come from the v2 writer. The other 6,317 v1 notes are classed as user-owned and skipped forever, so 1,736 are stale and 4,406 (≈70 %) are empty. (VAULT-1)
- **The stored v2 renders are mostly empty too** (4,068 / 6,294), because the 304 path re-renders from pre-R0 snapshots. Repair must start from a reparse of `data/raw`. (VAULT-3, PIPE owns the root cause)
- **Latent catastrophe:** Add-from-URL "Sync now" archives every note outside its scope (5 of 6 in the probe). It is masked only because the manifest has 5 rows, so fixing VAULT-1 first arms it. (VAULT-2)
- **Windows editor saves of tool notes fail with 422** (CRLF on disk vs LF in the editor), and protected ranges drift. (VAULT-4)
- **Protected regions silently drop user content** in common edits. One bad YAML frontmatter fails every sync. (VAULT-5, VAULT-6)
- **MOCs are generated then discarded.** Same-day digests overwrite each other. (VAULT-7, VAULT-8)
- **The vault API ignores ownership:**
  - tool notes can be deleted, moved and restored freely
  - path aliases bypass the guard
  - PUT writes `.obsidian/plugins/*/main.js`

  (VAULT-9, VAULT-10)
- **Index, search and links are effectively off.** (VAULT-11)
- **At real scale:** a full index takes 570 s, opening the biggest MOC 29 s, a rename 8.1 s. (VAULT-12)
- **Obsidian format gaps:** invalid tags, no aliases, Dataview-only dashboards, broken links and images, MAX_PATH overruns. (VAULT-17, VAULT-18)

## Real-vault stats

**Writer coverage** (real vault + DB, after run #13: success, 6,294 pages, 261 changed)

| Metric | Value |
|---|---|
| Notes in vault / under `APS/` | 6,328 / 6,322 |
| `APS/` notes from v2 writer (`page_id` + markers) | 5 (new paths, Oct 16) |
| `APS/` notes with mtime ≤ Oct 7 (v1) | 6,317 |
| `vault_manifest` / `note_index` / `note_links` rows | 5 / 5 / 0 |
| Notes differing from latest `page_versions.markdown` | 1,736 |
| `APS/` notes with empty body (H1 + portal link + breadcrumb) | 4,406 (≈70 %) |
| Latest `page_versions` empty | 4,068 / 6,294 (run 11: 3,789; run 13: 279; sdk_class 2,986, guide 986, changelog 41) |
| Sampled empties whose snapshot lacks `prose_markdown` | 400 / 400 |
| `documents.model_json` lossy (guide/SDK) | 2,692 / 3,000 |
| MOCs / last updated | 26 / all Oct 7 |
| Digests for 13 runs | 2 |

**Obsidian format** (real-vault scan + scan of materialised latest v2 renders)

| Check | Value |
|---|---|
| Line endings | CRLF in all 6,328 notes |
| Invalid tags | 2,199 (all `aps/dx-sdk-beta_v7.2.0`) |
| Dates with `+00:00` offset (quoted ISO) | 6,294 notes |
| Shared basenames / `aliases` emitted | 417 basenames over 1,074 files (`Overview` ×24, `API Basics` ×15) / 0 |
| MOC slug collisions | `_data.md` ×4, `_forma.md` ×2, tag `aps/data` ×4 |
| Largest MOC | 385 KB, 2,199 links |
| v2 renders: root-relative `/en/docs/…` links | 2,846 |
| v2 renders: broken relative links / images | 96 / 159 |
| v2 renders: wikilinks / multi-H1 / raw `<token>` | 0 / 163 / 232 |
| Max relative path | 239 chars |
| Over MAX_PATH (260): repo-local root / typical OneDrive root | 24 / 503 |
| Case collisions / forbidden OS chars / stems ending in `.` | 0 / 0 / 1 |
| MOC wikilinks resolving | 6,292 / 6,292 |

**Performance** (`probe_perf`: copy of the real vault, fresh sandbox DB, Windows)

| Operation | Measured |
|---|---|
| Full index | 569.8 s (90 ms/note) |
| `GET /file` on biggest MOC (2,199 links) | 29.3 s |
| Rename (sync link-rewrite scan) | 8.1 s |
| Largest folder tree (299 children) | 265 ms |
| Typical note GET | 55 ms |
| Search / resolve / backlinks | 23–37 ms |
| Writer DB connections per note | ≈7 |
| Adoption/re-render of 6.3k notes, apply only | ≈15–20 min (extrapolated) |

## Index

| ID | Severity | Title | Effort | Verified |
|---|---|---|---|---|
| VAULT-1 | Critical | v1 notes treated as user-owned and frozen; vault never got v2 output | M | ✓ |
| VAULT-2 | Critical | Scoped "Sync now" without `sources` archives every other note | M | ✓ |
| VAULT-3 | Critical | 70 % of notes and most v2 renders empty; repair needs raw HTML (PIPE) | M (with PIPE) | ✓ code path |
| VAULT-4 | High | Windows editor save of tool notes → 422 (CRLF); protected range drifts | S–M | ✓ |
| VAULT-5 | High | Region merge silently drops user content | M | ✓ |
| VAULT-6 | High | One malformed YAML fails every sync; GET 500 | S | ✓ |
| VAULT-7 | High | MOCs generated then discarded; stale, colliding slugs | S–M | ✓ |
| VAULT-8 | High | Same-day digests overwrite; no note links | S | ✓ |
| VAULT-9 | High | API ignores ownership; move drops manifest; path-alias bypass | M | ✓ (lines corrected) |
| VAULT-10 | High | PUT writes any file type anywhere, incl. `.obsidian/` plugins | S | ✓ |
| VAULT-11 | High | Index, search, links unmaintained (5 notes) | M–L | ✓ |
| VAULT-12 | High | Per-note connections, per-link queries, sync rename scans | M | ✓ (lines corrected) |
| VAULT-13 | Medium | Disabling a source archives its tree | S | — |
| VAULT-14 | Medium | Archive/restore lifecycle incomplete | S–M | — |
| VAULT-15 | Medium | Stale tool tags/keys accumulate | S | — |
| VAULT-16 | Medium | Conflict copies collide, duplicate identity, no resolve flow | M | — |
| VAULT-17 | Medium | Obsidian format gaps | M + PIPE | — |
| VAULT-18 | Medium | Paths exceed MAX_PATH | S–M | — |
| VAULT-19 | Medium | Plan preview isn't a vault plan; plan-only writes | S | — |
| VAULT-20 | Medium | Rename rewrite corrupts links; writes through junctions | M | — |
| VAULT-21 | Medium | Lost-update race: sync apply vs editor save | S | — |
| VAULT-22 | Medium | Non-UTF-8 files crash API and sync | S | — |
| VAULT-23 | Low | Unbounded `.trash/`, `_Archive/`, `_Meta/Conflicts/` | S | — |
| VAULT-24 | Low | Filename sanitisation gaps | S | — |
| VAULT-25 | Low | Test/settings hygiene around vault paths | S | ✓ (`vault_router.py:10`) |
| VAULT-26 | Low | Tree API / indexer gaps vs doc 11 §8 | S | — |

"—" = not spot-checked (only Critical/High were required).

## Critical and High

### VAULT-1 [Critical] Legacy (v1) notes are treated as user-owned and frozen forever; the real vault never received v2 output

Verified ✓ (`writer.py:75-91`, the `True` return at lines 89-90; `migrate/v2.py:37`)

**Evidence**
- After run #13 the DB has 5 manifest rows and 5 index rows. 6,317 of 6,322 `APS/` notes date from ≤ Oct 7, and only 5 (new paths, Oct 16) have `page_id` and markers.
- 1,736 notes differ from their latest version. For example, `APS/Forma APIs/Developer's Guide/Field Guide/Relationships.md` lacks the "Containers vs. BIM 360 Projects… Domain Entities…" prose.
- `_should_skip_existing_path` returns SKIP "user-owned" when there is no manifest row and no `page_id`. `migrate v2` "Does not rewrite the vault".
- Doc 11 §7 promised: "Notes created before v2 get markers on first v2 render".
- `probe_writer` A: a v1 note stays stale after re-sync, and no manifest row is created.

**Impact**
- No content fix since R0 (prose, joining, escaping, `page_id`) has reached the vault.
- Every note shows as `owner: user`, so generated text is freely editable.
- Obsidian shows stale docs while Changes and digests report them as changed.

**Root cause:** the ownership heuristic assumes a fresh v2 vault, and there is no adoption path.

**Fix**
- With no manifest row, adopt a note as tool-owned legacy if:
  - its frontmatter has tool keys (`source_id` + matching `cdn_source`/`display_name`), or
  - its path equals `page_registry.note_path`.
- For adopted notes: wrap the body as generated, leave the user region empty, write the markers and upsert the manifest.
- Ship it as `tas-sync vault adopt [--dry-run]` and as a `migrate v2` step:
  - back up first
  - report adopted / skipped / conflicts
  - run only after the VAULT-3 reparse and after the VAULT-2 fix

**Verify**
- Golden "v1 vault → v2 sync": 0 skips, markers everywhere.
- On a real-data copy: adopted ≈ 6,317, manifest = note count, and empty bodies only where upstream is empty.

### VAULT-2 [Critical] A single-page or subtree "Sync now" (any scoped job without `sources`) archives every other note in the vault

Verified ✓
- `AddFromUrlDialog.tsx:65`: `syncJob.start({ scope: resolved.scope })`
- `web/jobs.py:91-111`: `source_filter=sources`, which is None
- `discover.py:45`: the scope is applied to every enabled source
- `sync_service.py:283-287`
- `writer.py:148-160`
- `sources/scope.py:54-56`: leaf `page.url_path` match

**Evidence**
- How it happens:
  1. No `sources` is sent, so `source_filter=None`.
  2. The scope then applies to **every** enabled source.
  3. `discovery_complete` evaluates to True.
  4. Every unseen tool manifest row is archived.
- Page-mode scope matches the leaf `url_path`, so it also pulls same-named pages (`overview`, `getting-started`) from every API.
- `probe_scope_archive` (6 notes, 2 APIs): a one-page sync moved 5 of 6 to `_Archive/`, including the unrelated *Data Exchange GraphQL* tree. 5 registry rows became `removed`.
- `probe_scope_recover`: the recovery sync re-creates the notes **without user text** (it stays stranded in `_Archive`). The duplicates and the `removed` status remain, and the earlier digest is overwritten.

**Impact:** a mass relocation that breaks links and separates user regions from their notes. After VAULT-1, one click would archive ≈ 6,300 notes.

**Root cause:** the archive decision is global while scope is per job and per source. "Discovery complete" is conflated with "no `--source` filter".

**Fix**
- Archive only the `page_id`s of sources fully discovered with *whole* scope in this run, and never on page or subtree jobs.
- The UI and resolver send `sources: [source_id]`, and the API rejects a `scope` without `sources`.
- Match pages by full chain key, not leaf.
- Require confirmation when archives exceed > 2 % or > 50 notes.

**Verify**
- Golden page, subtree, no-sources and persisted-scope scenarios: 0 archives outside the scope.
- UI e2e: "Sync now" leaves other APIs intact.

### VAULT-3 [Critical] 70 % of vault notes are empty, and the stored v2 renders are empty too, because repair depends on raw HTML (cross-ref PIPE)

Verified ✓ for the code path (`pipeline/page.py:83-89` on 304 and `:115-121` on fetch failure both render from `store.latest_snapshot(key)`). The data counts come from audit forensics and were not re-run.

**Evidence**
- 4,406 notes hold only the H1, portal link and breadcrumb (e.g. `APS/AEC Data Model API/Change History/Changelog.md`).
- 4,068 of 6,294 latest versions are empty.
- 400 of 400 sampled empties have no `prose_markdown` in their snapshot (they predate R0).
- `documents.model_json` is lossy for 2,692 of 3,000 pages.

**Impact:** the core product, faithful notes, is broken on real data. VAULT-1 alone would just write empty notes.

**Root cause:** re-rendering from pre-R0 snapshots instead of full documents (owned by PIPE).

**Fix (vault side)**
1. Reparse `data/raw` (new `PARSER_VERSION`).
2. Persist documents.
3. Render.
4. Adopt and apply (VAULT-1).

Tag the resulting versions `origin=tool`. PIPE must render from documents, never snapshots.

**Verify:** after repair, `empty_body_notes` ≈ the number of upstream-empty pages, checked against the raw HTML.

### VAULT-4 [High] On Windows, saving any tool-owned note from the Vault editor fails with 422, and the protected range drifts

Verified ✓
- `writer.py:45-49`: `write_text` with no `newline=`
- `vault_router.py:240-248`: `.generated.strip()` compare
- `web/src/ui/adapters/CmMarkdownEditor.tsx:101`: ranges captured in `useEffect(..., [])`
- `CmMarkdownEditor.tsx:107`: `current !== value`

**Evidence**
- On Windows, `write_text` in `_atomic_write`, `fs_ops.py`, `emit.py` and others emits CRLF; all 6,328 notes are CRLF.
- GET returns the raw CRLF text, but CodeMirror's `doc.toString()` emits LF.
- `probe_crlf`:
  - an LF edit to the user region only returns **422**; the CRLF version of the same edit returns 200
  - `generated_range` is off by 19 (start) and 32 (end) chars
- Ranges are never mapped through edits.
- The value-sync effect likely marks every CRLF note dirty on open (inferred; FE/UXJ to confirm).

**Impact:** the headline feature, editing the Notes section of a generated note, is broken on the user's platform, and the protection highlights the wrong span.

**Root cause:** text-mode writes, compared byte-wise and measured in offsets against an LF editor buffer.

**Fix**
- Write with `newline="\n"` (or bytes).
- Normalise CRLF → LF before the region compare and in `generated_range`.
- Compute the etag on the normalised text, or keep bytes and document it.
- Frontend: keep the ranges in a `StateField` mapped through transactions, and recompute them when the file changes.

**Verify**
- pytest LF/CRLF matrix for PUT.
- vitest: the span stays correct after edits above it.
- Playwright save on a Windows CI runner.

### VAULT-5 [High] Protected-region merge silently drops user content in common edit patterns

Verified ✓
- `regions.py:49-58`: `split("---", 2)`, no BOM handling
- `regions.py:65-90`: keeps only the text between the markers and after the end marker
- `regions.py:96-98`: non-list `tags` become `[]`
- `CmMarkdownEditor.tsx:32`: `fromA < range.end && toA > range.start` allows an insert exactly at the start

**Evidence** (`probe_regions`, pure functions):
- These lose user content with no conflict:
  - text above the begin marker
  - deleted markers (e.g. "remove HTML comments" linters)
- BOM files lose the user frontmatter key.
- A string `tags: my-tag` loses the user tag.
- `note: a---b` is truncated to `a`.
- Duplicated blocks produce 2 begin markers.
- PUT accepts text above the marker whenever the generated text is equal.

**Impact:** silent loss of user notes, which is exactly what protected regions exist to prevent.

**Root cause:** naive frontmatter splitting, and a merge that only recognises the canonical layout.

**Fix**
- Parse frontmatter with a line-anchored regex (`^---\r?\n(.*?)\r?\n---\r?\n`) and strip the BOM.
- Treat non-whitespace outside `[frontmatter | generated]` as user content: move it into the user region, or raise a conflict.
- For marker-less tool notes, compare the body hash with `vault_manifest.generated_sha`. On mismatch, save a conflict copy first.
- Coerce string tags to a list.
- Server-side, reject PUTs that change content outside the user region.

**Verify:** table tests for all 12 probe cases.

### VAULT-6 [High] One malformed YAML frontmatter in any note fails every subsequent sync, and GET returns 500

Verified ✓ (`regions.py:55`: unguarded `yaml.safe_load`; `vault_router.py:149`: `parse_note` in `GET /file`)

**Evidence**
- `parse_note` is reached from `build_plan` (via `_should_skip_existing_path` and `merge_with_existing`) and from GET.
- `probe_writer` B: one `my_alias: [oops` makes the next run `failed` with `ParserError`, and **no** note is updated.

**Impact:** one typo in Obsidian bricks syncing until the user finds the file.

**Root cause:** no YAML error handling, and no per-file error isolation.

**Fix**
- Catch `yaml.YAMLError` in `parse_note` and treat it as drift: write a conflict copy that keeps the raw user YAML, then restore the tool frontmatter.
- Isolate per-file errors in plan and apply: log, continue, and mark the run `partial`.

**Verify:** run is `partial`, a conflict row exists, the other notes are updated, and GET returns 200 with `frontmatter_error`.

### VAULT-7 [High] MOCs are generated and thrown away; existing MOCs are stale and their slugs collide

Verified ✓
- `sync_service.py:178-181`: slug = first word of the title
- `writer.py:111-113`: skips `_*.md`
- `emit.py:158-159`: `rmtree(staging_dir)`
- `moc.md.j2:12`: bare `[[{{ link }}]]`

**Evidence**
- MOCs go to staging, the writer skips them, and staging is deleted.
- `probe_writer` A: a fresh install has **no MOCs**.
- All 26 real MOCs date from Oct 7, and `_viewer.md` lacks the 5 notes added Oct 16.
- Slugs collide (`_data.md` ×4).
- The largest MOC is a flat 385 KB list of 2,199 links.

**Impact:** API entry points are missing or stale, links are ambiguous, and the slow open in VAULT-12 follows.

**Root cause:** MOCs sit outside the manifest/plan model and are filtered out by the `_` prefix rule.

**Fix**
- Make MOCs tool-owned: a manifest row with `page_id` `moc:{source_id}`, protected regions, and inclusion in plan and apply.
- Derive the slug from `source_id`.
- Use `[[path|Display]]` links grouped by breadcrumb (optionally one index note per folder).

**Verify:** the golden vault has MOCs, a new page appears in its MOC, and basenames are unique.

### VAULT-8 [High] "Append-only" change history isn't: same-day digests overwrite each other, and digests don't link to notes

Verified ✓
- `sync_service.py:213`: `f"{today.isoformat()} Weekly Digest.md"`
- `emit.py:68-77`: `shutil.copy2` overwrite
- `digest.md.j2:19-21`

**Evidence**
- Probe: run #1's digest (6 new pages) was replaced by run #2's empty digest the same day.
- Real vault: 13 runs, 2 digests.
- The template glues `*New page*- New page discovered` onto one line (real `_Changes/2026-10-16 Weekly Digest.md`).
- Entries link to the portal only.
- Doc 11 §3 specified `YYYY-MM-DD HHmm {scope} Digest.md`.

**Impact:** change history in Obsidian is lossy and can't be navigated.

**Root cause:** a date-only file name combined with an overwriting merge.

**Fix**
- Use a unique name (time + scope + run id), created exclusively.
- Skip or label empty digests.
- Give each change its severity and a `[[path|name]]` link.
- Add a weekly roll-up note.

**Verify:** two same-day runs give two digests, plus a golden digest snapshot test.

### VAULT-9 [High] The vault API doesn't enforce ownership: tool notes can be deleted, moved, or "restored" anywhere, moves drop the manifest, and Windows path aliases bypass the generated-region guard

Verified ✓
- `vault_router.py:220-224`: owner looked up by a non-canonical path. `safe_vault_relative` (`web/vault_paths.py:8-16`) only strips `..` and `.`.
- `vault_router.py:334-343`: deletes the *from* manifest row, then reads the *to* row.
- The audit cites `fs_ops.py:201-215` for restore, but the file has 143 lines. The behaviour is at **`fs_ops.py:95-109`** (`restore_trash`, no `.trash/` prefix check).

**Evidence** (`probe_api`)
- `DELETE /file` on a tool note returns **200** and drops the manifest row; restore doesn't bring it back.
- `PATCH` (move) returns 200, and the manifest is lost for both paths.
- `POST /trash/restore {trash_key: "<any tool note>"}` moved a tool note to `Notes/stolen.md`.
- `PUT ".../Enum Status.md."` and `PUT ".../Enum Status.md::$DATA"` return **200** and **modify the generated region on disk**.
- `PUT ".../Enum Status.md:hidden"` creates an NTFS alternate data stream.
- Recursive folder DELETE doesn't purge the index or manifest.
- Neither doc 11 §8 ("generated → 403") nor doc 16 V2.6 ("flagged with warning") is implemented.

**Impact:** orphaned tool notes, duplicates on the next sync and broken protection; the basis for VAULT-2-style split notes.

**Root cause:** no path canonicalisation, and no owner policy on CRUD.

**Fix**
- Canonicalise paths:
  - reject `:` in segments, trailing dots and spaces, reserved names, and control characters
  - look up the manifest by the canonical relative path from `resolve()`
- Return 403 for tool notes, or allow `force=true` with a warning.
- Transfer the manifest row on move.
- Restore only `.trash/…` keys, and restore the manifest row with them.
- Purge the index on delete.

**Verify:** pytest matrix covering the probe cases.

### VAULT-10 [High] PUT writes arbitrary file types anywhere in the vault, including `.obsidian/` plugin code

Verified ✓ (`vault_router.py:213-255`: no extension allowlist, no dot-segment denial, `write_bytes` at `:254`)

**Evidence**
- `probe_api` returns 200 for `.obsidian/plugins/evil/main.js`, `.obsidian/community-plugins.json` and `_Dashboards/x.exe`.
- `POST /file` also allows `.obsidian/x.md`.

**Impact:** a code-execution primitive in Obsidian (Electron/Node) the next time the vault opens with community plugins enabled. It is exploitable with LAN exposure, or with CSRF/DNS rebinding when auth is off (see the SEC findings), and it also pollutes tool folders.

**Root cause:** PUT validates traversal only, not file type or location.

**Fix**
- Allowlist `.md` and `.markdown`; assets go through a dedicated endpoint.
- Deny dot segments (`.obsidian`, `.trash`, `.git`, `.tas-sync*`).
- Cap the size at 2 MB, matching GET.
- Write atomically.

**Verify:** 400/403 tests per case.

### VAULT-11 [High] The note index, search, and links aren't maintained, so Quick Open, search, backlinks, and Links work on 5 notes

Verified ✓
- `vault/watch.py:40`: log-only stub
- `index_note_file` is called only from `writer.py:258` and `vault_router.py:320/344/413`; PUT (`:252-255`) never reindexes
- `db.py:1647`: LIKE search
- `db.py:1747`: `note_fts` written and never read elsewhere
- `wikilink_resolve.py:48`: title match
- `wikilink_resolve.py:60`: `ORDER BY note_path LIMIT 1`
- `indexer.py:29`: `kind=""`

**Evidence**
- 5 `note_index` rows, 0 `note_links`, and no reindex command or job.
- Probe: a retitled note is missed by search, and a body-word search returns `[]`.
- Links are stored as raw text:
  - `[[X|alias]]` and `[[X#Heading]]` stay unresolved
  - `/api/links` incoming uses an exact `dst` match and returns `[]`
  - `/api/links/graph` returns raw strings
- `[[Overview]]` from a Viewer note resolved to `APS/AEC Data Model API/Developer's Guide/Overview.md` (the vault has 24 Overview notes).

**Impact:** navigation is non-functional on the real vault, and links can open the wrong note.

**Root cause:** indexing is opportunistic, links are stored unresolved, and the resolver is not Obsidian's.

**Fix**
- `tas-sync vault reindex`, plus a startup and post-sync bulk job (one transaction).
- Index on every write path.
- The watcher reindexes, detects drift and emits `data_changed {vault}`.
- Store `src`, `raw`, resolved `dst_path`, `alias` and `anchor`.
- Use Obsidian resolution order:
  1. strip `|#^`
  2. exact path (± `.md`)
  3. unique basename
  4. same folder
  5. shortest path

  Never resolve by title, except via `aliases`.
- FTS5 search with `snippet()` and filters (API, kind, method, owner).

**Verify:** index count = note count, body search hits, alias and heading backlinks are counted, and a resolution matrix test passes.

### VAULT-12 [High] Performance: per-note connections and commits, per-link queries, and synchronous full-vault rename scans

Verified ✓
- `indexer.py:22-31`: 3 Store calls per note
- `db.py:191-199`: new connection and commit per call
- `vault_router.py:158-165`: `resolve_wikilink` per link
- The audit cites `fs_ops.py:218-244` for the rename scan; it is at **`fs_ops.py:112-138`** (`rewrite_wikilinks`, synchronous `vault.rglob("*.md")`).

**Evidence:** see the Performance table.
- Index: 569.8 s.
- MOC GET: 29.3 s, from several connections and a `LIKE '%/name'` scan per link.
- Rename: 8.1 s.
- The writer opens ≈7 connections per note, so adoption ≈ 15–20 min (extrapolated).

**Impact:** the UI freezes on MOCs, renames lag, and repair or reindex jobs take tens of minutes.

**Root cause:** a connection-per-call Store API, N+1 link resolution, and vault scans inside the request.

**Fix**
- One connection and transaction per batch (`executemany`), with `PRAGMA synchronous=NORMAL` under WAL.
- A per-request (or cached, invalidated) basename/path map for link resolution.
- Paginate or lazy-load `links` in `/file`.
- Rename rewrites as a background job driven by the reverse link index.
- `Server-Timing` header (doc 16 V4).

**Verify:** perf tests: index 6k notes < 30 s, MOC GET < 500 ms, rename < 1 s.

## Medium

**VAULT-13 [Medium] Disabling a source silently archives its whole tree on the next full sync**
- *Evidence:* `probe_disable` moved all 3 Data Exchange GraphQL notes to `_Archive/` (marked removed). `discover.py` iterates enabled sources only, and no `removed` events are recorded.
- *Fix:* archive only sources discovered this run. Disabling means "stop syncing, keep notes". Add an explicit "Remove API from vault" action with a plan preview, and record `removed` events.
- *Verify:* golden "disable → sync" makes 0 archives.

**VAULT-14 [Medium] Archive and restore lifecycle is incomplete**
- *Evidence:* a restored page keeps `status: removed` and `removed_at` (`probe_regions` #7). The registry stays `removed`, and the user region is stranded in `_Archive` next to a duplicate (`writer.py:164-205`, `regions.py:93-108`).
- *Fix:* on WRITE for a `page_id` with an archived copy, move the copy back (keeping its user region), drop the `status`/`removed_at` keys, set the registry active, and record `restored`.
- *Verify:* golden archive → reappear yields one note, with its user region and no `status` key.

**VAULT-15 [Medium] Tool frontmatter merge accumulates stale tool tags and keys**
- *Evidence:* `probe_regions` #6 ends with `['aps/x','aps/reference/http','aps/guide']`: the stale `aps/guide` persists (`regions.py:93-108`).
- *Fix:* the tool owns the `aps/*` and `http/*` namespaces (replace them, keep other tags). Delete missing tool keys, and record the emitted key set in the manifest.
- *Verify:* a re-render after a kind change leaves only the new tool tags plus user tags.

**VAULT-16 [Medium] Conflict copies: same-day collisions lose data, copies duplicate page identity, and there's no resolve flow**
- *Evidence:* probe C: 2 same-day conflicts gave 1 file and 2 rows, and "FIRST EDIT" was lost. `writer.py:238-249` writes a flat `__`-joined name (≤ 239 chars), non-atomically, with full tool frontmatter. There is no `POST /api/vault/conflicts/{id}/resolve` (doc 11 §8).
- *Fix:*
  - Name copies `_Meta/Conflicts/{date}/…/{stem} {HHmmss}-r{run}.md`.
  - Strip tool keys and add `conflict_of: "[[note]]"`.
  - Add resolve actions (keep mine / discard / diff).
  - Recommend Obsidian "Excluded files" for `_Archive/` and `_Meta/Conflicts/`.
- *Verify:* 2 same-day conflicts give 2 files, and resolve sets `resolved`.

**VAULT-17 [Medium] Obsidian compatibility gaps in the note format (real vault and v2 renders)**
- *Evidence* (see the format table):
  - **Tags:** 2,199 invalid tags, because the "Obsidian-safe tags" in doc 11 §3 were never implemented (`render/markdown.py:27-41`).
  - **Dates:** they use `+00:00` offsets (Obsidian likely expects local `YYYY-MM-DDTHH:mm[:ss]`; inferred, not checked in Obsidian). They are keyed by `page_key` (`pipeline/page.py:20`), so `first_seen` reset from 10-05 to 10-16.
  - **Dashboards:** they need the undocumented Dataview plugin. They contain a stale `WHERE file.name != "_ACC"` and are overwritten every run (`sync_service.py:247-252`, `emit.py:68-77`).
  - **Renders:** link, image and H1 problems (PIPE). Table cells are unescaped (`page.md.j2:90,110`).
- *Fix:*
  - Slug tags (`aps/dx-sdk-beta_v7-2-0`).
  - Key `first_seen` by `page_id`, emitted as a date plus an offset-less timestamp.
  - Emit `aliases` (`METHOD path`, display name).
  - Default to Bases `.base` dashboards (core plugin in Obsidian ≥ 1.9), with Dataview optional; make dashboards tool-owned or write them once.
  - Implement the §3 link and image rewriting, and escape all cells.
- *Verify:* a vault scan shows 0 invalid tags, 0 root-relative links and 0 broken images, and a dashboard edit survives a sync.

**VAULT-18 [Medium] Windows path length exceeds MAX_PATH**
- *Evidence:* max relative path is 239. 24 notes exceed 260 under the repo-local root and 503 under OneDrive. Conflict copies add ≈ 27 chars. Without `LongPathsEnabled`, Python errors crash apply and fail the run.
- *Fix:* cap segments (≈ 80) and the total budget (≈ 180) with a stable hash suffix. `doctor` checks `LongPathsEnabled` and the root length, and Settings warns.
- *Verify:* a scan shows max path ≤ budget, and `doctor` flags a long root.

**VAULT-19 [Medium] Plan preview isn't a vault plan, and the plan-only path still writes**
- *Evidence:* `cli.py:58-76` `run --plan` only counts staging files (`vault/plan_preview.py`), and there is no `GET /api/jobs/{id}/plan`. With `plan_only=True`, `_Changes`, `_Dashboards` and `_Meta` are still merged before the guard (`writer.py:287-310`).
- *Fix:* report the `build_plan` counts and lists, including "skipped: user-owned", which would have exposed VAULT-1. Move the merges after the guard, and feed the plan into the VAULT-2 confirmation.
- *Verify:* `run --plan` leaves vault mtimes unchanged and prints the action counts.

**VAULT-20 [Medium] Rename link-rewriting corrupts links and can write outside the vault through junctions**
- *Evidence* (`probe_api`):
  - `[[Overview#Intro|intro]]` → `[[Notes/A/Summary.md]]`.
  - Every `[[Overview]]` is rewritten on any Overview rename (stem over-match; cited `fs_ops.py:236`, actual `:130`).
  - Extension-less links are missed, and rewrites inside generated regions cause conflicts.
  - **A file outside the vault was rewritten through a junction** (`rglob`; cited `fs_ops.py:225`, actual `:119`).
- *Fix:*
  - Rewrite only links that resolve to the old path (VAULT-11).
  - Keep the heading, alias, embed and link style, and skip generated regions.
  - Use `os.walk(followlinks=False)` and skip `is_junction()`.
  - Write atomically, with preview and confirm (doc 16 V2.6).
- *Verify:* a rename matrix covering aliases, headings, same-stem notes and a junction fixture.

**VAULT-21 [Medium] Lost-update race between sync apply and editor saves**
- *Evidence:* PUT uses a non-atomic `write_bytes` (`vault_router.py:252-254`), and `If-Match` is optional and not RFC-quoted. The conflict dialog saves without an etag (`VaultWorkspacePage.tsx:523`), and there is no lock shared with the writer.
- *Fix:* atomic temp + replace writes. Require `If-Match` for existing files (doc 16 §5). Return 409 with `Retry-After` for tool notes while a vault job holds the sync lock.
- *Verify:* PUT without `If-Match` is rejected, and a concurrent apply + PUT test loses nothing.

**VAULT-22 [Medium] Non-UTF-8 files crash the API and the sync**
- *Evidence:* PUT over a latin-1 file returns **500** (`vault_router.py:230`, unhandled `UnicodeDecodeError`). The writer's `read_text(encoding="utf-8")` (`writer.py:123-124`) fails the run.
- *Fix:* the API returns 415, and the writer skips the file with a warning.
- *Verify:* latin-1 fixture → PUT 415 and a run `partial` with a warning.

## Low

| ID | Title | Evidence | Fix | Effort |
|---|---|---|---|---|
| VAULT-23 | Unbounded `.trash/`, `_Archive/`, `_Meta/Conflicts/` | No retention in `web/retention.py`; doc 16 V2.6 promised trash pruning | Retention settings + job; size dashboard | S |
| VAULT-24 | Filename sanitisation gaps | `emit.py:18-22` keeps `# ^ [ ]` and trailing dots/spaces, with no reserved-name guard (`PUT Notes/CON.md` succeeds). Same-path pages overwrite silently in staging (0 today, undetected). Real vault: 0 such chars, 1 stem ending in `.` | Single slugifier with collision suffixing + tests | S |
| VAULT-25 | Test/settings hygiene around vault paths | `tests/helpers/golden_env.py` patches `tas_sync.config.get_settings`, but routers hold their own imported reference (`vault_router.py:10`), so router tests resolve the default repo paths. `tests/test_vault_api.py` sets `vault_dir` via YAML, which a dev `.env` `TAS_VAULT_DIR` overrides (`config.py:96-103`) | Autouse fixture setting all `TAS_*_DIR` to `tmp_path` and asserting resolved paths; settings via FastAPI `Depends`. Cross-ref OPS | S |
| VAULT-26 | Tree API / indexer gaps vs doc 11 §8 | No `changed_in_run`/`conflict`/`removed` badges; `owner` wrong for legacy notes; unreadable junctions listed (400); `depth` ignored; `kind` always empty; no `/file` `mtime` (doc 16 §5) | Implement the badges and fields | S |

**VAULT-25 guardrail incident (evidence of the hazard).** In the audit's first `probe_api` run, one DELETE resolved to the **real** vault path: the probe had patched `tas_sync.config.get_settings`, but `vault_router` held its own imported reference. The request returned 404 before any write. Nothing was modified (no files newer than the probe start in `vault/` or `data/`, `git status` clean), and the coordinator confirmed this independently. Any test combining the golden env helper with routers can touch real user data.

## Recovery procedure for the existing vault

**Proposed, not implemented.** Derived from VAULT-1/2/3/4/6/12.

1. **Land prerequisites:**
   - VAULT-2 (adoption arms it)
   - VAULT-6 (YAML isolation)
   - VAULT-4 (`newline="\n"`)
   - ideally VAULT-12 batching; otherwise expect ≈ 15–20 min of apply
2. **Pause scheduled syncs** and close Obsidian.
3. **Back up** `vault/` and `data/state.db` (the `migrate v2` backup helper copies both).
4. **Reparse** `data/raw` with a new `PARSER_VERSION` and persist full `documents` (PIPE).
5. **Render** from documents (not snapshots) into staging, tagged `origin=tool`.
6. **Run `tas-sync vault adopt --dry-run`** and review the adopted / skipped / conflict counts. Expect adopted ≈ 6,317 and 0 archives.
7. **Adopt and apply.**
8. **Reindex** (`tas-sync vault reindex`, single transaction).
9. **Verify counts:**
   - manifest rows = `APS/` note count, and `note_index` = vault note count
   - `note_links` > 0
   - `empty_body_notes` ≈ upstream-empty pages
   - 0 `APS/` notes without markers
   - MOCs current (after VAULT-7)
   - rerun the vault scan against the tables above

## Strengths to keep

- **Manifest-driven per-file writes** with temp + `os.replace`. `APS/` is never `rmtree`'d.
- **Protected-region design:** HTML-comment markers with a SHA. The user region survives repeated renders (×3), and generated-region edits are detected and copied out. Harden the edge cases; keep the design.
- **Path traversal defence:** `safe_vault_relative` + `resolve()` + `relative_to()` blocks `..`, absolute, drive-letter and UNC paths, and reads through junctions.
- **Tree API:** paging, folders first, hidden dot-entries, batched manifest lookup (doc 16 V0.1/V0.2 done).
- **GET /file:** 413/415, etag, structured 409 with the current content. Trash with undo for user deletes.
- **YAML via `safe_dump`:** stable key order and no mixed property types across 6,328 notes. 0 case collisions, 0 forbidden chars, and all 6,292 MOC wikilinks resolve.
- **Atomic archive model** (`_Archive/APS/...` with `status: removed`) and decision D1.

## Planned but not implemented (doc 11 §7–8, doc 16 → status)

| Doc ref | Item | Status |
|---|---|---|
| 11 §7 | Pre-v2 notes get markers on first v2 render | **Missing** (VAULT-1) |
| 11 §3 | Obsidian-safe tags; no MOC slug collisions | Missing (VAULT-7, VAULT-17) |
| 11 §3 | `_Changes` append-only, `YYYY-MM-DD HHmm {scope} Digest.md` | Missing (VAULT-8) |
| 11 §3 | Links → wikilink or absolute portal URL; CDN-absolute images; single H1 | Missing: 2,846 root-relative links, 159 broken images, 163 multi-H1 |
| 11 §3 / D2 | `vault.download_images` → `_Assets/{source_id}/` | Missing (no setting) |
| 11 §5 | Plan exposed (`run --plan` counts; `GET /api/jobs/{id}/plan`) | Partial: staging file count (VAULT-19) |
| 11 §5 | Archive only when discovery complete **for the scope** | Broken (VAULT-2, VAULT-13) |
| 11 §6 | `removed` / `moved` / `renamed` page events | Not recorded |
| 11 §8 | `/vault/search` with snippets and filters | Partial: LIKE; FTS unused (VAULT-11) |
| 11 §8 | `/vault/asset`, `/vault/links?scope=`, `POST /vault/conflicts/{id}/resolve` | Missing; `/api/links` returns raw strings |
| 11 §8 | Tree badges (`changed_in_run`, `conflict`, `removed`) | Missing (VAULT-26) |
| 11 §8 | Generated-note PUT accepts only user region + user keys | Partial: generated compare only; tool keys editable; bypasses (VAULT-9) |
| 11 §8 | CRUD for user-owned only (generated → 403) | Missing (VAULT-9) |
| 11 §9 | Watcher updates index, detects drift, emits `data_changed` | Stub (`watch.py:40`) |
| 11 §14 | `vault: {archive_removed, download_images, user_notes_dir}` | Missing |
| 16 V2.6 | Atomic CRUD; manifest/index updates; rename preview + confirm; delete `If-Match`; trash retention; tool-owned warnings | Partial/missing (VAULT-9, 20, 21, 23) |
| 16 §5 | PUT requires `If-Match`; search `snippet`; `/file` `mtime` | Missing |
| 16 V4 | `Server-Timing`; slow-request log | Missing |
| 16 §5 | SSE `data_changed` with `vault` | **Done** (`web/jobs.py:186`) |
| 14 D4 | Vault git history | Out of scope (enhancement 4) |

## Enhancement opportunities (ranked)

1. **Vault doctor and repair job + Overview tile.** It runs this report's scan (empty notes, invalid tags, ambiguous links, long paths, CRLF, conflicts, unadopted notes) and offers one-click *Repair* (reparse → render → adopt → reindex) with a dry-run and a backup. It would have exposed VAULT-1 and VAULT-3 weeks earlier.
2. **Obsidian-native output profile:**
   - Bases dashboards, with Dataview optional
   - `aliases`
   - nested tags (`aps/<api>/http/post`, `aps/scope/data-read`)
   - hierarchical MOCs or folder notes
   - a `[!info] Generated by tas-sync` callout
   - an opt-in "Configure Obsidian" button for excluded folders
3. **Change-aware notes:** a "Recent changes" callout in the generated region (severity, digest and diff links), plus `version_no`, `last_changed_run` and `breaking_since` properties.
4. **Optional vault git history (D4):** one commit per run (in the vault or in a shadow repo under `data/`) for per-note history and cheap rollback after incidents like VAULT-2.
5. **Companion Obsidian plugin:** locks generated regions (preventing VAULT-5 at the source), shows a conflict banner with "Open diff in tas-sync", and runs a scoped sync of the current note.
6. **Sink-agnostic writer:** a `VaultTarget` interface (Obsidian, MkDocs/Docusaurus, JSON/NDJSON, `llms.txt`) over the same documents and manifest.
7. **Image download (D2 opt-in)** to `_Assets/{source_id}/`, with content-hash names, dedupe and retention. Fixes the 159 broken images.
8. **"Create linked note"** from a generated note: backlink plus `page_id` context, defaulting to `Notes/`.
9. **Safer lifecycle UX:** archive-count plan preview and confirm, "keep notes" on disable, restore from archive, one-click conflict resolution.
10. **Faceted vault search:** FTS5 snippets plus property facets (`http_method`, `scopes`, `api`, `page_kind`); doubles as an agent/MCP query surface.
