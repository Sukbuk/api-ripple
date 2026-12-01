# APIRipple roadmap

Date: 2026-11-09 · Status: **current**. This file and [README.md](README.md) replace the per-version roadmaps (`00`, `v2/14`, `v3/25`, `v4/36`, `v6/50` §5) as the single plan. Delivery is tracked in [`docs/tasks/todo.md`](../tasks/todo.md) using the IDs below.

## 1. Where the product stands

APIRipple watches API documentation and contracts (APS TOC, OpenAPI, URL lists, feeds), writes an Obsidian vault, and records each change with evidence and a risk label. It runs as a Tauri desktop app with a frozen Python sidecar, a browser app, a CLI, a read-only MCP server and a Postman collection builder.

| Area | State on 2026-11-09 | Evidence |
|------|---------------------|----------|
| Sync pipeline, registry, adapters, vault writer | Works on real data; 97 runs, last 53 all succeeded | `data/state.db` `runs` |
| Change intelligence (risk, evidence, version links) | Version links now written: every row since run 44 (4,871) has one | `changes.before_version_id` |
| Feed quality | **Not trustworthy yet.** 66,477 of 77,244 rows are baseline, but 10,767 stay visible; 6,685 of them are "prose section" rows with no before/after text, and runs 46 to 60 (2026-11-05) added about 4,850 after the parser moved to 2.1.0 without a baseline | DB queries, `pipeline/constants.py:3` |
| Usage | 0 of 77,244 rows reviewed | `changes.review_status` |
| Navigation (v6 P1) | Five groups built (Today, Library, Sources, Explore, Settings); gate not proven | `web/src/layout/navConfig.tsx` |
| v6 P2 to P6 (tiers, customers, briefs, deadlines, tray, AI) | Backend scaffolding in `cf9b512`; no proof, partial UI, AI key from env only | `intel/`, `ai/`, `keychain.rs` stub |
| Desktop build | Release build fixed 2026-11-04; installers built by CI, never installed on a clean machine | lessons 2026-11-04 |
| Tests | 468 pass locally (1 wheel-install test blocked by the sandbox, WinError 10106) | local run 2026-11-09 |
| Distribution | Unsigned, no auto-update, no LICENSE, versions out of sync, release workflow not gated on CI | §4 R-items |

## 2. Decisions for v1.0.0 alpha (owner, 2026-11-09)

| ID | Decision |
|----|----------|
| D-15 | Alpha scope is v6 P0 (trust the feed), P1 and P4 (navigation, first run) and shipping. P2 to P6 stay in the code, hidden behind flags that are off by default, and become 1.1 to 1.4. |
| D-16 | Alpha ships for Windows x64 and macOS arm64, unsigned (macOS ad-hoc), with tested install instructions. Linux builds keep running in CI and are not supported for the pilot. |
| D-17 | The repo stays at the personal, private `Sukbuk/api-ripple` (renamed from `Sukbuk/tas-sync`; the old URL redirects) for the alpha. Moving it to an Autodesk org, changing the identifier and code signing are beta work (§6). |
| D-18 | Git: `main` is the trunk and default branch; all merged branches are deleted; work happens on short branches merged by PR with CI. Releases are tags on `main`. |

All earlier decisions (D1 to D6, D-1 to D-14) are listed in [README.md](README.md#decisions-log).

## 3. Definition of done for v1.0.0-alpha.1

The alpha ships when all of these hold, each with a CI run link or a written manual record (lessons 2026-10-22):

1. A pilot user installs from a GitHub release on a clean Windows and a clean Mac, follows the guide, and has a first synced source in under 10 minutes without editing a file.
2. Their Today feed after a second sync contains only upstream rows. A test fails if a reparse or a parser-version bump adds feed rows.
3. The owner's own feed, after the reclassification in T2, lists every remaining row with readable before/after evidence, and the open count is recorded.
4. Every primary destination is at most two steps from Today, and an e2e journey passes with both mouse and keyboard, with axe clean.
5. alpha.1 updates itself to alpha.2 through the in-app updater, if the updater spike (R2) lands; otherwise the guide documents a manual upgrade that keeps data.
6. CI is green on `main` for the tagged commit; the release is marked pre-release and lists known issues.

## 4. v1.0.0 alpha work items

Size: S under a day, M one to three days, L more. Priority: **B** blocks the alpha; **Q** quick win, do in alpha; **N** nice to have.

### T: trust the feed (v6 P0, remaining)

| ID | Pri | Size | Item |
|----|-----|------|------|
| T1 | B | M | **Parser- or adapter-version baseline.** Record the parser and render version per run. The first run of a source under a new parser version writes its rows as baseline, with origin `parser_upgrade`. Bump the adapter version whenever parser output changes. Root cause of runs 46 to 60. |
| T2 | B | M | Reclassify existing artifact rows (runs 11, 15, 19 and 46 to 60, plus "prose section" rows whose before and after are both null) with the T1 rule. Dry run with counts, automatic backup, rehearsal on a copy, before and after counts in the PR (lessons 2026-10-22, 2026-11-01). |
| T3 | B | M | Evidence (v6 P0.3, E5): word-level before/after from stored versions; a change without evidence is not shown in the feed, only in History. |
| T4 | B | M | Glued words and status-code parse (v6 P0.5, E7): confirm the root cause in `parse/html_parser.py`, add a golden test, pin hashes, then reparse only as tagged baseline. |
| T5 | Q | S | One definition of "healthy" for the Home KPI and badge (v6 P0.6, E10). |
| T6 | B | S | Gate test: a two-run golden vault on a clean install, plus "reparse or parser bump adds no feed rows". |
| T7 | Q | S | Rollup (v6 P0.4): mass add and remove on one page shows as one "restructured" item. |

### U: navigation and first run (v6 P1 and P4)

| ID | Pri | Size | Item |
|----|-----|------|------|
| U1 | B | S | Prove the P1 gate: e2e two-step journey from Today, mouse and keyboard, axe on Today, Library, Sources (`v6/51` open boxes). |
| U2 | B | S | Feature flags off by default and hidden in the nav and Settings: Cypher and Ontology (unless `feature_neo4j`), AI, customers, tiers, briefs, deadlines. The Neo4j banner moves to Settings. |
| U3 | B | M | First-run flow in the desktop app: choose a vault folder (native dialog), pick sources from a short list (not all 26), weekly schedule on by default (v6 §8 Q2 default), start the first sync. |
| U4 | B | M | Workspace root: one root for `config/` and `data/` (platformdirs), never `vault_dir.parent` (`workspace.py:23-30`). `init` and `serve` resolve the same root (`cli.py:57`, `init_workspace.py:20-25`). Dev-checkout detection requires this repo's `pyproject.toml` (`config.py:22-32`). Existing owner workspace keeps working (test with a copy). |
| U5 | B | S | Allow `vault_dir` to change from the UI with a restart prompt (`web/restart_only.py`, `config_router.py:79-84`). |
| U6 | Q | S | Default config: `settings.example.yaml` uses `APIRIPPLE_*` and `graph_rebuild_after_run: false`; fallback `sources.yaml` base URL matches the shipped one (`workspace.py:99`). |
| U7 | N | S | Theme flash from the inline script blocked by CSP; Artifakt font 404s (ship the fallback stack cleanly). |

### R: release engineering

| ID | Pri | Size | Item |
|----|-----|------|------|
| R1 | B | S | One version source: `pyproject.toml` set to `1.0.0a1` (PEP 440) and `1.0.0-alpha.1` (SemVer) for Tauri and Cargo. `__version__` via `importlib.metadata`; FastAPI and `/api/v1` read it (today they say 1.0.0 while the package says 0.1.0); `build.py` stamps Tauri and Cargo in CI only, so the local tree stays clean. |
| R2 | B | M | Spike, then build: Tauri updater plugin with a signing key in repo secrets, `latest.json` from tauri-action. **Open issue:** release assets on a private repo need auth to download, so the updater and the pilot need a reachable channel (§7 Q1). |
| R3 | B | S | `release.yml`: run only after CI passes on the tag; `prerelease: true` for `-alpha`/`-beta` tags; attach browser archives to the release; drop Docker from alpha releases (or fix the tag on manual dispatch and stop pushing `:latest` for pre-releases). |
| R4 | B | S | `ci.yml` runs on push to `main` (already) and `main` becomes the GitHub default branch (G2). |
| R5 | B | S | Tauri hardening: a real CSP instead of `null`; `devtools` feature only in debug; attach to an existing `:8765` server only in debug builds or when its build ID matches (`sidecar.rs:140-143`). |
| R6 | B | S | Windows bundle: NSIS per-user install (no admin, fits an unsigned pilot); drop MSI from alpha targets. macOS arm64 DMG, ad-hoc signed. Detail in [RELEASE-1.0-ALPHA.md](RELEASE-1.0-ALPHA.md) §3. |
| R7 | B | S | `LICENSE`: MIT, done 2026-11-09 (D-19). Still to do: generated third-party notices for Python, npm and Rust dependencies, `CHANGELOG.md` starting at 1.0.0-alpha.1. |
| R8 | B | M | Clean-machine smoke: install, first run, first sync, uninstall, reinstall keeps data, on a Windows VM and a Mac. Recorded in the PR. |
| R9 | Q | S | Dependencies: declare `beautifulsoup4` and `tzlocal`; remove unused `deepdiff` and `sqlalchemy` (check `numpy` against the PyInstaller spec first); move `neo4j`, `rdflib` (and `networkx` if only graph uses it) to the `graph` extra. |
| R10 | Q | S | Migration runner: one backup per upgrade, not per migration, and none for a new empty DB (`store/migrate_runner.py:78`). |

### D: docs and pilot

| ID | Pri | Size | Item |
|----|-----|------|------|
| D1 | B | M | Pilot install guide (draft: [`docs/guide/install.md`](../guide/install.md)): download, SmartScreen "More info, Run anyway" and macOS `xattr -dr com.apple.quarantine`, first run, where data lives, upgrade, uninstall, how to send the diagnostics log. |
| D2 | B | S | Rewrite `docs/guide/getting-started.md` for the desktop app and current nav names; move the developer install (`pip install -e .` plus `npm run build`) to `CONTRIBUTING.md`. |
| D3 | Q | S | Known issues and privacy note: loopback API has no auth unless a token is set; AI is off; nothing leaves the machine except fetches to the configured documentation hosts. |
| D4 | B | S | Pilot plan: 3 to 5 TAS users (v6 §8 Q3), a feedback channel, a 30-minute interview script, go or no-go criteria for beta. |

### G: git and process

| ID | Pri | Size | Item |
|----|-----|------|------|
| G1 | B | S | PR `feat/v5-plans` into `main`; CI green; this closes the "CI link pending" debt for v5 and v6 items that the run proves. |
| G2 | B | S | `main` is already the GitHub default branch and `feat/plans` is deleted (2026-11-09). Delete `feat/v5-plans` after G1 merges; point local clones at `https://github.com/Sukbuk/api-ripple.git`. |
| G3 | Q | S | Branch protection on `main`: PR plus green CI required. |
| G4 | Q | S | Tag `v1.0.0-alpha.1` on `main` when §3 holds. |

## 5. Low-hanging bugs (do inside the alpha, each S)

| ID | Bug | Where |
|----|-----|-------|
| BUG-1 | Job worker loop swallows every exception without a log line | `web/jobs.py:230` |
| BUG-2 | Reparse failures counted but never logged; a broken `sources.yaml` ignored silently by the fetch policy | `pipeline/reparse.py:199,206`, `fetch/policy.py:45` |
| BUG-3 | AI model ID hard-coded to a dated model | `ai/client.py:11` |
| BUG-4 | `desktop/launcher.py` duplicates `_repo_root` with a different parent depth than `config.py` | `desktop/launcher.py:18-23` |
| BUG-5 | User agent advertises the old personal repo URL (`Sukbuk/tas-sync`, since renamed); `.env-example` a placeholder one | `brand.py:12`, `.env-example` |
| BUG-6 | `docker/requirements-freeze.txt` still pins `tas_sync` from git | `docker/requirements-freeze.txt:50` |
| BUG-7 | Portal links double the path (`/en/docs/en/docs`), from the v4 A1 notes; verify, then fix | `registry/urls.py` |
| BUG-8 | `migrate v2` fails on a non-UTF-8 console | `migrate/` |
| BUG-9 | Dead code: `core/document.py` unused; `reparse.py` and `relations/` are tiny re-exports | `source/apiripple/` |
| BUG-10 | Weekly digest template prints "*New page*- New page discovered" (E8) | `render/templates/digest.md.j2` |

## 6. Roadmap after the alpha

| Release | Theme | Content | Gate |
|---------|-------|---------|------|
| 1.0.0-alpha.N | Pilot fixes | Bugs from the pilot; updater carries them | Pilot go or no-go (D4) |
| 1.1 | Triage (v6 P2, P8) | Tiers, snooze, "catch me up", customer model and "affects me" (D-12), label transparency, visual polish | Feed on real data under 200 open items; keyboard journey |
| 1.2 | Briefs (v6 P3, P7) | Customer brief with citations; digest rebuilt on the same engine; deadline extraction and ICS feed | Brief generated offline from fixtures with citations |
| 1.3 | Desktop (v6 P5) | Tray, OS notifications for the top tier, deep links to a change, open in Obsidian | A notification deep link opens the right change in the packaged app |
| 1.4 | Optional AI (v6 P6) | **Claude Code CLI** (`claude -p`) as primary corp path; BYOK Anthropic API fallback; versioned task prompts, cache/audit; keychain (`keychain.rs`) for API key; brief, explain, ask with disclosure | AI off by default; provider explicit or auto-detected CLI; no key in settings.yaml |
| 1.5 (candidate) | API coaching decks | Build a source-grounded, editable coaching deck from API documentation, optionally paired with a saved Postman collection and a reusable PowerPoint template profile | A useful deck can be made without a collection; cited facts, saved profile reuse, and branded PPTX export work on a clean install |
| Beta (2.0) | Org-ready | Move the repo to an Autodesk org; final identifier (`com.autodesk.*`) with an app-data migration; Windows code signing and Apple notarization; macOS x64 or universal; opt-in crash and usage reporting | Signed installers pass managed-laptop policy |

## 7. Long-term and structural work

Schedule these alongside feature releases, one or two per release, rather than as a rewrite.

| ID | Item | Why |
|----|------|-----|
| L1 | Data retention: cap `data/backups` (about 5.5 GB on the owner's machine, mostly 567 MB DB copies), raw HTML and job logs; a `doctor` report of disk use | Disk growth is unbounded |
| L2 | Split `store/db.py` (2,211 lines, about 115 functions) into per-domain repositories | Every change touches one module |
| L3 | One config source: `config/` and `vault-templates/` at the repo root duplicate `defaults/`; keep only the packaged defaults | They will drift |
| L4 | Secrets in the OS keychain instead of plaintext `.env`; optional token on the loopback API | Local processes can drive the API today |
| L5 | Shared per-host rate limiter; `Document` as the stored model (v4 open items) | Fetch etiquette and one model |
| L6 | Reconcile the v3 findings register (12 Critical, 55 High) item by item against current code; close each or re-file it in §5 | It has never been reconciled |
| L7 | Remove the `tas_sync` and `TAS_*` aliases at 2.0 | Legacy name, deliberate until then |
| L8 | Docker and server mode for teams, only if the pilot asks for shared use (v6 §6: the pilot is single-user) | Avoid building for an audience that is not there |
| L9 | Package hygiene: `__init__.py` in `pipeline/`, `migrate/`, `identity/` | Relies on implicit namespace packages |

## 8. Open questions

| # | Question | Default until answered |
|---|----------|------------------------|
| Q1 | Where do pilot users download installers and updates? Release assets on a private repo need GitHub access. | Add pilot users as read-only collaborators; the updater spike (R2) checks whether the endpoint can be reached without a token, else updates stay manual for the alpha |
| Q2 | Who are the 3 to 5 pilot users, and when? (v6 §8 Q3) | Owner's routine drives design until interviews happen |
| Q3 | Brief output format (v6 §8 Q1) | Markdown note only |
| Q4 | Is a commercial or internal-use licence statement required, and may `@adsk/weave-shadcn` be redistributed inside the installer? | Internal use only; check with the weave team before the first installer leaves the owner's machine |

## 9. Candidate feature: API coaching slide decks (post-alpha proposal)

Status: proposed for a post-alpha release; this work is not part of v1.0.0-alpha.1. Keep it behind a feature flag until template fidelity, content quality, and packaged-app behavior meet the gates below.

### Goal and user flow

Let a user create a practical, source-grounded coaching presentation for an API that APIRipple knows about. The saved Postman collection is optional: a user can choose an API and endpoints directly, or use a collection's selected endpoints and order as the deck's practice path.

1. Open **Library → Coaching decks** and choose a source/API, then either select endpoints or optionally select a saved Postman collection.
2. Choose the learner audience and experience level, goal, session length, language, and detail. Defaults should be editable per deck.
3. Select an existing template profile or upload a `.pptx` / `.potx` file. Review the available slide layouts and assign them to deck roles such as cover, section divider, concept, request example, workflow, exercise, and summary.
4. Review and edit the proposed outline and source-backed slide content. Omit sections that lack evidence; see the source URL and documentation version for each factual section.
5. Preview the deck, then download an editable `.pptx`; optionally download a `.zip` with the deck and the selected Postman collection/environment files.

### Scope and defaults

- First source is APIRipple's normalized HTTP endpoint and documentation data. Keep source selection independent of APS branding; adapters for other API documentation formats can feed the same coaching model later.
- Deck creation must work without a saved Postman collection. When one is selected, its endpoint membership and order seed the practice sequence; its auth/variable settings may inform setup slides, but secret values are never copied.
- Accept `.pptx` and `.potx` directly. Also allow a `.zip` containing only supported presentation packages so an archive such as the supplied reference can be imported. Reject legacy binary `.ppt` with a clear instruction to save it as `.pptx` or `.potx` first. Export `.pptx` only in the first release.
- Treat uploaded decks as design references by default. Do not use their sample copy as API teaching content. Keep only explicitly selected cover, disclaimer, or reference slides; otherwise retain the theme, master, layouts, and approved visual assets while replacing example slides.
- Content generation works with AI off. An optional configured AI provider may help organize or explain selected documentation, following existing D-3 and D-13 opt-in rules; it must not add unsupported API facts. Every factual statement needs a source reference, and gaps must be omitted or labeled for review.
- The feature remains local-first. Store template files in a managed application data directory and profile metadata/mappings in the local database; do not put large template binaries in SQLite or upload them to a remote service.

### Agnostic architecture

Keep the API-learning content, template profile, optional Postman context, and PowerPoint implementation behind separate contracts:

- **Coaching source adapter:** consumes normalized `PageDocument` / HTTP endpoint records and source links. The initial adapter reads the existing APIRipple store; future connectors can provide the same model without changing slide composition.
- **Coaching brief and evidence model:** holds learner settings, selected operations, source snippets, source URL/version/hash, and a proposed outline. It is independent of Postman and the presentation library.
- **Postman context provider:** resolves a saved collection to the same selected endpoint/document records and preserves its ordering. Reuse existing Postman repository and export behavior rather than duplicating collection construction.
- **Template profile:** stores the original file path and hash, format, imported theme and slide dimensions, layout inventory, and a user-editable mapping from semantic slide roles to layout/placeholder identifiers. Keep extraction metadata versioned so it can be regenerated if the renderer changes.
- **Deck renderer:** owns PPTX parsing, template application, slide creation, speaker notes, and validation behind an export interface. Choose the implementation only after a compatibility spike against the supplied `.potx` files; keep the content model independent of that choice.

Existing integration points include `source/apiripple/postman/repo.py` (saved selections and document reads), `source/apiripple/web/routers/postman_router.py` (preview and export routes), `source/apiripple/parse/models.py` (`PageDocument` and `HttpEndpoint`), and `web/src/features/postman/` (the current builder flow).

```mermaid
flowchart LR
  S[API documentation adapters] --> B[Coaching brief and evidence]
  P[Saved Postman collection<br/>optional] --> B
  B --> C[Coaching outline and content]
  C --> R[Deck renderer]
  T[Saved template profile<br/>PPTX or POTX] --> R
  R --> O[Editable PPTX]
```

### Implementation phases

| Phase | Size | Work | Exit gate |
|-------|------|------|-----------|
| C1: renderer and template spike | S | Compare PPTX engines and prove load/edit/export, including speaker notes, for both supplied `.potx` variants. Verify 16:9 page size, master/footer/logo, cover, divider, content, two-column and custom layouts; check text fit and missing-font behavior. Confirm how to remove example slides while retaining the selected design. | Both templates round-trip with the expected theme/layouts and no malformed package; record limits before committing to an engine. |
| C2: upload and profile library | M | Add safe upload, template inventory, profile create/edit/duplicate/delete, layout preview and role mapping. Store file bytes on disk with a configurable limit (64 MiB per file initially, sufficient for the 40 MB sample) and profile metadata in SQLite. | Reopening the app preserves profiles; invalid or unsupported files produce actionable errors; a profile can be reused by a second deck. |
| C3: coaching brief and source flow | M | Add API/source and endpoint selection independent of collections; add optional collection context; collect audience, goal, experience, length, language and outline preferences. Build deterministic content from supported docs, with optional opt-in AI assistance and citations. | A deck outline can be prepared for an API with no collection, or from a collection; each content claim maps to current documentation; missing material is visible instead of invented. |
| C4: template-driven PPTX export | L | Apply role mappings, add operation examples, workflow/exercise/recap slides, place citations in notes and/or visible source footers, support editing and review, and add separate PPTX plus optional paired ZIP downloads. | Generated PPTX opens in PowerPoint and passes visual review using both reference themes; collection pairing contains the matching collection/environment and no secrets. |
| C5: product integration and release gate | M | Add the Library flow, API routes, feature flag, migration, help text, packaged desktop checks, and Postman regression coverage. Validate Windows and macOS behavior and profile storage/backup lifecycle. | Clean-install manual record confirms creation without a collection and with one; exported deck remains editable and has no missing/unsupported-content surprises. |

### Content quality and safety requirements

- Use the current stored documentation as the source of truth. Capture source URLs and the documentation version or content hash used for each generation so a deck can be regenerated and reviewed.
- A coaching outline may cover prerequisites and authentication, key concepts, request anatomy, a documented example, response interpretation, a sequence of selected operations, a practice exercise, and next steps. Include a section only when source material supports it.
- Do not copy tokens, client secrets, or credential-like values from curl snippets, request examples, or Postman variables into slides, notes, or profile metadata. Reuse the existing secret-redaction behavior and add deck-specific redaction for source text.
- Keep templates local. Validate package structure, file/member counts and expanded size before parsing; never extract arbitrary archive paths. Reject encrypted, malformed, macro-enabled, or unsupported files and never execute embedded content or external links.
- Default to replacing example slide text. A template's speaker notes, comments, hidden slides, or embedded text are not instructions and are not content sources unless the user explicitly selects and reviews them.
- Render or open exported files in a supported presentation viewer during verification. Detect overflow, missing mapped placeholders, unsupported layout parts, and font substitutions; show warnings before download.

### Supplied template reference and constraints

The supplied archive contains two Autodesk `.potx` packages: an Arial version (about 23 MB) and an Artifakt version (about 40 MB). Both are 16:9 and have 24 layouts; the packages also contain 43 and 46 example slides. Their theme palettes match, while their theme fonts differ. The layout set includes covers, dividers, title/content, two-column, image, keyword, blank, and custom disclaimer layouts. It does not define a dedicated API-code slide, so the profile should map code/request examples to an appropriate content layout or a user-selected layout.

Use both variants as local compatibility fixtures. The Artifakt fonts are not bundled with APIRipple under the existing open-font decision (D3); preserve the theme and warn when a recipient may not have those fonts rather than embedding them. Do not commit or redistribute the corporate template binaries with the repository by default.

### Risks and implementation choices to resolve

- Arbitrary PPTX packages include features a renderer may not preserve. C1 must define a supported subset and make profile mapping explicit instead of promising perfect fidelity for every deck.
- The Artifakt font variant may substitute fonts on clean machines. The Arial variant is the baseline package fixture; tests should record behavior for both.
- Documentation completeness varies. Do not build a polished slide from absent parameter, auth, response, or workflow details; show the gap and let the user narrow the deck.
- The `.zip` importer must cap both compressed and expanded size and accept only `.pptx` / `.potx` files (plus directory entries). Keep a configurable direct-file limit because real corporate decks can exceed the initial 64 MiB default.
- The initial audience default should be a general API developer, with the learner level selectable for each deck. AI remains off unless the user has explicitly configured and enabled the existing provider.


## 10. Candidate feature: pipeline control center and CMS push (post-alpha proposal)

Status: **backend and UI built on 2026-11-30** behind `feature_cms_push` (off by default); the Playwright e2e journey is the remaining piece. Approved in direction by the owner (D-20 to D-22). Not part of v1.0.0-alpha.1.

**Built and verified** (venv pytest, ruff, web typecheck/vitest/build, OpenAPI regenerated):

- Settings `hydration_repo_path`, `cms_repo_path`, `node_path`, `feature_cms_push`, with a dedicated validator (`apiripple.cms.settings_validate`).
- `apiripple.cms.runner`: spawns the aps-hydration tool, streams its NDJSON to the job reporter, with a version handshake, timeout and process-tree kill on cancel. Tests in `tests/test_cms_runner.py`.
- `cms_preview` and `cms_push` jobs (`apiripple.cms.jobs`) on the existing queue; `/api/cms/*` router with the server-side preview-to-push binding; migration `015_cms_pipeline.sql` and `CmsPipelineRepo` for the audit log (rehearsed on a copy of the live DB). Tests in `tests/test_cms_api.py`, `tests/test_cms_settings.py`.
- Web **Pipeline** page (`web/src/features/cms/`) behind the feature flag: overview, preview and push with acknowledgement, needs-attention inbox, history, health; a Settings → CMS push section; nav entry; job labels and query invalidation. Pure logic tested in `web/src/features/cms/pipeline.test.ts`.
- Guide: [docs/guide/cms-push.md](../guide/cms-push.md).

**Remaining:** the Playwright e2e journey (CC-C5) and switching on automation (needs a CMS git remote; see the aps-hydration roadmap). The aps-hydration side (Phase A protocol: NDJSON events, `--version`, `HYDRATE_TAS_SYNC_DB`, expect-flags) is built in that repo.

The full cross-repo plan is [`05-control-center.md`](../../../docs/plan/05-control-center.md) in the aps-hydration repo (the parent folder of this checkout). This section is the tas-sync side of it.

### Goal

tas-sync becomes the control center for the documentation data pipeline. From a **Pipeline** page a person sees the state of the chain (sync, bundle, verify, preview, push, CMS), previews an update, pushes it into the aps-platform-solutions CMS, and reads the history. Triggering is manual only.

### Shape

- tas-sync **calls aps-hydration** (a Node tool) as a subprocess. It does not re-implement the producer. aps-hydration is the only code that reads the store into a bundle, verifies it and writes into the CMS, so the CMS write boundary (`data/generated/` only) lives in one tested place.
- Two **required** settings: `hydration_repo_path` and `cms_repo_path`. Optional: `node_path`, `feature_cms_push`.
- Two job kinds on the existing queue: `cms_preview` and `cms_push`, with phases, logs and cancel.
- A push applies exactly the previewed bundle onto exactly the previewed CMS state, bound by a manifest hash and a CMS fingerprint, or is refused.
- Potentially breaking changes or unmapped sources require an explicit acknowledgement.
- Every preview, push and refusal is recorded in a new `cms_pipeline` table (migration 014).

### Extension points (verified in the code, 2026-11-30)

| Need | Where |
|------|-------|
| Settings fields | `config.py` `Settings`; `config_persist.py` `PERSIST_FIELDS`, `FIELD_GROUPS`; `config_router.py` `ConfigUpdatePayload` |
| Feature flag | `features.py`; `/api/system/features`; `useFeatures.ts`; `navConfig.tsx` |
| Job kinds | `features.py` allow-list; `web/jobs.py` `_execute_job`, `_data_resources`; `jobLabels.ts`, `queryInvalidation.ts` |
| Subprocess pattern | `diff/oasdiff.py` (lookup, version probe, minimal env, timeout); `ai/providers/claude_cli.py` (`CREATE_NO_WINDOW`) |
| Router | new `web/routers/cms_router.py`, included in `web/app.py` |
| Persistence | new migration `014_cms_pipeline.sql` |
| UI | new `web/src/features/cms/`; route in `App.tsx` and `lazyPages.tsx`; `SettingsPage.tsx` section; `SetupChecklist.tsx` |
| Notifications | `notify/hub.py` `emit_notification_event` (`cms.push.completed`, `cms.push.failed`) |

### Constraints found, to design around

- **The path validator is wrong for these fields.** `path_safety` accepts a missing directory, an empty directory or one carrying the ownership marker, and is keyed on names ending `_dir`. An existing Node repo fails all three. Do not name the settings `*_dir` and do not add them to `PATH_FIELDS`; write a dedicated validator (exists, directory, has `src/cli.mjs`; CMS has `content/apis/` and `data/generated/`).
- **A forgotten whitelist entry saves nothing.** `save_settings_yaml` silently drops keys not in `PERSIST_FIELDS`, and the PUT ignores unknown keys, so a field missing from either shows a "saved" toast and persists nothing. Test persistence explicitly.
- **There is no required-setting concept.** The Pipeline page needs a "Connect the CMS" state, and the routes return `CMS_NOT_CONFIGURED` until both paths are valid.
- **The queue is single-slot and global, with no dedupe for non-sync kinds.** A `cms_*` job waits behind a sync and the reverse. Add a 409 when a `cms_*` job is already active.
- **No subprocess streaming or cancel-kill pattern exists.** Use `Popen`, forward each NDJSON line to `reporter.phase` and `reporter.log`, and terminate the process tree on `JobCancelled`. Python sidecars on Windows need unbuffered output (lessons 2026-11-03); the Node child writes line-delimited JSON, so flush per line.
- **`runs` and the Runs UI are sync-only in practice.** The Runs page filters `kind = 'sync'`, and `finish_run` needs page counts. Use the dedicated `cms_pipeline` table for history instead of a new run kind.
- **Migrations are checksum-locked and auto-applied by the live app.** Rehearse `014` on a copy of the database first (lessons 2026-11-01).
- **Every route or schema change needs `npm run generate:api`**, committing `web/openapi.json` and `web/src/api/generated/`, or CI fails the drift check. The schemathesis smoke test fuzzes new routes; the bundle budget check caps JS size.
- **Migration number.** `014` is taken by page discovery (§11), so the CMS pipeline table is `015_cms_pipeline.sql`.
- **`brand_lint` runs in CI.** Use `APIRIPPLE_*` env names.
- **Desktop needs Node 22.5 or newer on the machine.** Surface this in the health check. A native `cms_bundle` sink (the existing plan, §4 of the aps-hydration tas-sync plan) removes the requirement later.

### Phases

| Phase | Delivers |
|-------|----------|
| A (aps-hydration) | Machine protocol: NDJSON events, version handshake, `HYDRATE_TAS_SYNC_DB`, expect-flags, result fields |
| B (tas-sync backend) | Settings and validators, runner, job kinds, router, migration, history, tests, regenerated OpenAPI client |
| C (tas-sync UI) | Pipeline page: overview, preview and push, inbox, history, health; settings section; setup-checklist item |
| D | Guide page `docs/guide/cms-push.md`, changelog, lessons |
| E (stretch) | Undo last push, restoring the exact previous bytes under the CMS's `data/generated/` |

### Open questions

| # | Question | Default until answered |
|---|----------|------------------------|
| Q5 | May the UI edit the CMS source map (`content/shared/source-map.json`, editorial content)? | No. The inbox offers copy-ready snippets only |
| Q6 | Is "undo last push" worth building, or is `git revert` in the CMS enough? | `git revert`; Phase E stays a stretch |
| Q7 | How long may a preview stay valid? | 24 hours, or until the next sync finishes |

## 11. Candidate feature: page discovery for Web pages sources (post-alpha)

Status: implemented behind `feature_discovery`, off by default (D-23). Not part of v1.0.0-alpha.1. Tracked in [`docs/tasks/todo.md`](../tasks/todo.md) as S1 to S8.

### Goal

A `url_list` source tracks exactly the pages it lists, so a page the site adds next to them goes unnoticed. For each domain where you turn it on, discovery reads the links inside the pages you already track and suggests the ones inside a fence you control. You accept a suggestion, which adds it as a page of the source, or dismiss it for good.

### Bounds

| Bound | Rule |
|-------|------|
| Network | The scan makes no requests. It reads the raw HTML that sync already stored (`data/raw/`, D5). |
| Reach | One hop from tracked pages. The tracked set grows only when you accept a suggestion. |
| Hosts | A candidate's host must be in the source's consented `allowed_hosts`. Discovery never adds a host. |
| Paths | Per-domain `include_prefixes` and `exclude_prefixes`. An empty include list means the deepest common folder of the source's own pages. |
| Files | http(s) only; fragments and query strings stripped; non-HTML extensions skipped. |
| Volume | `max_new_per_scan` (default 25, ceiling 100); at most 100 open suggestions per domain; accept refused when the source already has 100 pages. |
| Memory | A dismissed URL never comes back; URLs already tracked in the domain are skipped. |
| Switches | Global `feature_discovery` (APIs return 403 when off) and a per-domain toggle. |

### Shape

- `discovery/site_links.py` `scan_domain`: links from stored raw HTML, fenced, ranked by how many tracked pages link to each, written to `source_candidates` (migration `014_discovery.sql`, which also adds `domains.discovery_json`).
- Runs after a successful sync of a `url_list` source in a domain with discovery on, and from **Scan now** on the domain page. No new job kind.
- Accepting adds a `page` target to the source; the next sync reads it and its first version is baseline, so the feed gets no rows from it.

### Not in this release

New APS products or versions, OpenAPI specs and feeds linked from pages, sitemap crawling (needs robots.txt and L5), and any auto-add mode.
