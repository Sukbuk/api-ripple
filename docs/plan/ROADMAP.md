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
| 1.4 | Optional AI (v6 P6) | Key in the OS keychain (`keychain.rs`), model in settings, first-use disclosure, brief drafting, explain a change, ask the vault with citations; AI never sets risk | AI off by default; no key on disk; citations link to evidence |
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
