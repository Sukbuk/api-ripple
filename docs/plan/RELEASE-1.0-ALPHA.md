# Release plan: v1.0.0-alpha.1

Date: 2026-11-09 · Status: **in progress** · Parent: [ROADMAP.md](ROADMAP.md) (IDs match its §4). This file is the step-by-step plan to the first tag; ROADMAP holds the why and everything after it.

## Goal

A pilot user downloads one file, double-clicks it and has APIRipple running, with no Python, Git, terminal or admin rights. Their feed shows only real upstream changes.

## Owner decisions (2026-11-09)

- Licence: **MIT** (`LICENSE`, declared in pyproject, Cargo, npm and the Tauri bundle). The vendored `@adsk/weave-shadcn` tarball is not covered by it; the third-party notices (R7) must list it with its own terms.
- Desktop install stays as simple as possible (§3).
- Alpha scope, platforms, repo home and git model: ROADMAP D-15 to D-18.

## 1. Steps

Each step is one PR into `main` with green CI. A box is ticked in `docs/tasks/todo.md` only with the CI run link.

| Step | Content | ROADMAP IDs | Exit check |
|------|---------|-------------|------------|
| 0 | Get `main` green: merge PR `feat/v5-plans` | G1 | All CI jobs green on the PR (§2) |
| 1 | Release plumbing | R1, R3, R5, R6, R7, R9 | A manual dispatch of `release.yml` on `main` makes a draft pre-release with exactly the files in §3 |
| 2 | Trust the feed | T1, T3, T4, T5, T6, T7 | Gate test T6 fails when the parser version is bumped without a baseline (prove it can fail), then passes |
| 3 | Backlog reclassification (data, not code) | T2 | Dry run counts, backup, rehearsal on a DB copy; before and after counts in the PR |
| 4 | First run and workspace | U2, U3, U4, U5, U6 | Fresh-profile test: install, first run, first sync, with no file edited |
| 5 | Docs and pilot | D1 (draft done: `docs/guide/install.md`), D2, D3, D4, BUG-1 to BUG-10 | Guide followed word for word on a clean machine (R8) |
| 6 | Release | R8, G4 | §4 checklist |

Step 2 can run in parallel with step 1. Step 4 needs step 1's version source.

## 2. CI status (PR `feat/v5-plans` into `main`)

The first run on the PR failed in 10 of 11 jobs. Reproduced in a clean clone; causes and fixes:

| Job | Cause | Fix | State |
|-----|-------|-----|-------|
| python (4) | (1) `test_real_sources_yaml_imports_every_source` read `config/sources.yaml`, untracked in `78919df`. (2) `test_installed_wheel_seeds_workspace_outside_repo` had failed since it was written: `init` never seeded vault templates, and the test dropped `SYSTEMROOT` | (1) packaged default (`c386b01`); (2) `init` seeds templates, test keeps the OS environment (`64f503a`) | Fixed: 469 of 469 in a clean clone with fresh dependencies |
| web | OpenAPI drift: v6 routes added without regenerating `web/openapi.json` and the client | Regenerated (`5c54eef`); typecheck passes | Fixed locally |
| e2e | 28 of 77 failed. Never run on the v6 UI commits. Two real defects: the Logs button name (axe on every page) and the Today feed toolbar clipped so its buttons could not be clicked; plus the shell blanking while a lazy page loads, and journeys still written for the v5 navigation | `41416a7` (UI), `c7280ef` (tests) | Fixed: 77 of 77 pass twice in a clean clone |
| packaging (Windows) | Not reproduced: the browser build and frozen-backend smoke pass in a clean clone on Windows | Re-run; read the log if still red | Open |
| packaging (Ubuntu, macOS), desktop | Linux and macOS cannot be reproduced here; `cargo clippy -D warnings` and `cargo test` pass on Windows | Re-run; read the logs of any job still red | Open |

Lesson recorded: after untracking files, run the suite in a fresh clone before pushing.

## 3. Desktop installation design (simplest path)

| Choice | Decision | Why |
|--------|----------|-----|
| Files per release | One per supported OS: Windows `APIRipple_<v>_x64-setup.exe` and macOS `APIRipple_<v>_aarch64.dmg`. No MSI, no Linux packages, no browser archives on the release page (keep them as CI artifacts) | One obvious download |
| Windows installer | NSIS, `installMode: currentUser` | No admin rights, no UAC prompt; works on managed laptops where MSI needs elevation |
| macOS | DMG, drag to Applications, ad-hoc signed | Standard Mac install; the guide covers "Open Anyway" |
| First launch | No setup wizard in the alpha.1 guide beyond choosing sources; U3 adds vault folder, short source list and weekly schedule | Defaults over configuration (v6 principle 4) |
| Data | Per-user folder outside the app (`%LOCALAPPDATA%\apiripple`, `~/Library/Application Support/apiripple`) | Reinstall and uninstall never lose data |
| Updates | Alpha.1: download and run the newer installer (data kept). In-app updater (R2) only once the download channel works without a GitHub token (ROADMAP §8 Q1) | A private repo's release assets need auth |
| Release notes | Every release lists the two direct download links first, then known issues | The user should not have to read anything else |

Config changes for step 1 (R6): `bundle.targets` set to `["nsis", "dmg"]`; `bundle.windows.nsis.installMode` set to `"currentUser"`; `release.yml` uploads only those two files and marks `-alpha` tags as pre-release.

## 4. Release checklist (step 6)

- [ ] `main` green; version `1.0.0a1` (Python) and `1.0.0-alpha.1` (Tauri, Cargo, npm) from one source (R1)
- [ ] `CHANGELOG.md` entry and third-party notices in the bundle (R7)
- [ ] Clean Windows 11 VM: follow `docs/guide/install.md` exactly; first sync works; reinstall keeps data; uninstall works (R8)
- [ ] Clean Apple silicon Mac: same (R8)
- [ ] Tag `v1.0.0-alpha.1` on `main`; the release is a pre-release with the two files and known issues
- [ ] Pilot users have read access to the repo (ROADMAP §8 Q1) and the feedback channel (D4)

## 5. Risks

| Risk | Mitigation |
|------|-----------|
| SmartScreen or IT policy blocks the unsigned installer | Per-user NSIS avoids elevation; if policy still blocks it, signing (ROADMAP beta) moves into the alpha |
| macOS Gatekeeper changes make "Open Anyway" harder | `xattr` fallback in the guide; notarization is beta work |
| A pilot user's first sync of all 26 sources takes very long | Guide says to turn off unused sources first; U3 ships a short default list |
| Feed noise reappears after the next parser change | T1 plus the T6 gate test |
