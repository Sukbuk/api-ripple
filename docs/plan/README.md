# Plan index

Start with **[ROADMAP.md](ROADMAP.md)**. It is the only current plan: product state, v1.0.0 alpha scope, work items, bugs and the release roadmap. Delivery is tracked in [`docs/tasks/todo.md`](../tasks/todo.md).

The numbered documents below are kept in place because code, migrations and tests cite them by path. Read them as references or history, not as plans.

## Document status

| Document | Status | Use it for |
|----------|--------|------------|
| [ROADMAP.md](ROADMAP.md) | **Current** | What to build next and why |
| [RELEASE-1.0-ALPHA.md](RELEASE-1.0-ALPHA.md) | **Current** | Step-by-step plan to the v1.0.0-alpha.1 tag, CI status, desktop install design |
| [v6/50-second-opinion.md](v6/50-second-opinion.md) | Reference | Evidence E1 to E11, principles, the detail behind v6 phases P0 to P8 |
| [v6/51-verification-pass.md](v6/51-verification-pass.md) | Reference | Open alpha checks for U1 |
| [v5/40-distribution.md](v5/40-distribution.md) | Reference | Sidecar contract, build flavours, Docker, unsigned installs |
| [v4/32-target-architecture.md](v4/32-target-architecture.md) | Reference | Registry, adapters, schedules, URL rules (cited by `registry/` and migration 007) |
| [v4/33-change-intelligence.md](v4/33-change-intelligence.md) | Reference | Risk, evidence, watchlists (cited by `intel/` and migration 008) |
| [v4/37-postman-collections.md](v4/37-postman-collections.md) | Reference | Postman builder (cited by `postman/` and migration 009) |
| [v2/15-vault-contract-v2.md](v2/15-vault-contract-v2.md) | Reference | Vault layout and protected regions |
| [v3/findings/](v3/findings/) | Reference | Defect register, not yet reconciled (ROADMAP L6) |
| `SPEC.md`, `00` to `03` | History | v1 spec, bug audit, job progress spec, v1 UI spec |
| `v2/` (other files) | History | v2 second opinion, architecture, roadmap R0 to R9 |
| `v3/` (other files) | History | v3 assessment and roadmap M0 to M9 |
| `v4/` (30, 31, 34, 35, 36) | History | Copilot review, brand, v4 UX, weave plan, A0 to A9 roadmap |

## Decisions log

| ID | Date | Decision | Source |
|----|------|----------|--------|
| D1 | 2026-10 | Archive removed pages rather than delete | v2/14 §4 |
| D2 | 2026-10 | Images link to the CDN | v2/14 §4 |
| D3 | 2026-10 | Fonts: open (Artifakt not bundled) | v2/14 §4 |
| D4 | 2026-10 | Vault git integration out of scope | v2/14 §4 |
| D5 | 2026-10 | Keep raw HTML | v2/14 §4 |
| D6 | 2026-10 | Non-APS sites out of scope; reversed by D-2 | v2/14 §4 |
| D-1 | 2026-10-22 | Local-first | v3/README |
| D-2 | 2026-10-22 | Pluggable sources and outputs | v3/README |
| D-3 | 2026-10-22 | AI is opt-in | v3/README |
| D-4 to D-10 | 2026-10-26 | Rename to APIRipple; four concepts; SQLite registry; evolve `changes`; one scheduler; weave brand plus ADSK schemes; MCP early | v4/README |
| D-11 | 2026-11-01 | Existing change rows may be marked baseline (reversible) | v6/50 |
| D-12 | 2026-11-01 | A customer is a source set plus an endpoint manifest | v6/50 |
| D-13 | 2026-11-01 | The Claude API is acceptable for optional AI | v6/50 |
| D-14 | 2026-11-01 | The Inbox merges into Today | v6/50 |
| D-15 | 2026-11-09 | Alpha scope: P0, P1, P4 and shipping; P2 to P6 behind flags | ROADMAP §2 |
| D-16 | 2026-11-09 | Alpha on Windows x64 and macOS arm64, unsigned | ROADMAP §2 |
| D-17 | 2026-11-09 | Repo stays personal and private for the alpha | ROADMAP §2 |
| D-18 | 2026-11-09 | `main` is trunk and default; merged branches deleted | ROADMAP §2 |
| D-19 | 2026-11-09 | MIT licence; desktop install kept to one file per OS (per-user NSIS, DMG) | RELEASE-1.0-ALPHA |
| D-20 | 2026-11-30 | The CMS push calls the aps-hydration tool rather than porting it into tas-sync; tas-sync owns orchestration, UI and history | ROADMAP §10 |
| D-21 | 2026-11-30 | A push stages, previews, then writes files into the CMS's `data/generated/` only; commit and PR stay manual; triggered manually only | ROADMAP §10 |
| D-22 | 2026-11-30 | The control center covers a status dashboard, a needs-attention inbox, push history and audit, and settings with health checks | ROADMAP §10 |
| D-23 | 2026-11-30 | Page discovery is suggest-only, makes no network requests, is fenced to consented hosts and per-domain path prefixes, and is toggled per domain | ROADMAP §11 |

## Rules for plan changes

- Change the plan by editing ROADMAP.md, not by adding a new numbered version folder.
- Add a decision row here when the owner decides something.
- A checkbox in `todo.md` is ticked only with a CI run link or a written manual record (lessons 2026-10-22).
