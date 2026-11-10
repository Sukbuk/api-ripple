# 50: Second opinion and UI/UX proposal (v6)

Date: 2026-11-01 · Status: **direction approved by the owner on 2026-11-01 (decisions D-11 to D-14 below); phase-level go-ahead is still requested before each phase.** Superseded as the plan by [`../ROADMAP.md`](../ROADMAP.md) on 2026-11-09; kept as the evidence and design reference. · Branch: `feat/v5-plans`

| ID | Decision (owner, 2026-11-01) | Consequence |
|----|------------------------------|-------------|
| D-11 | The existing 72,373 change rows may be marked as baseline (reversible). | P0.1 is a flag, not a delete, and still needs a dry run, backup and rehearsal on a copy. |
| D-12 | A "customer" is both a named set of sources and a manifest of endpoints. | P2 "affects me" and P3 briefs share one customer model: sources plus an optional endpoint manifest. |
| D-13 | The Claude API is acceptable for the optional AI features. | P6 uses the Anthropic API with a user-supplied key. Sending Autodesk-internal content is still the user's call, so the first-use disclosure stays. |
| D-14 | The Inbox merges into Today. | P1 stands as written; Today holds the tiered list, History is a tab. |

Direction from the owner (2026-10-31): audience is the owner plus a small Technical Adoption Specialist (TAS) pilot; the desktop app (Tauri) is the surface to optimise first; optional bring-your-own-key AI is in scope; the stated pain points are navigation and IA, finding what matters, and setup weight.

## 1. Verdict

APIRipple has strong plumbing (registry, adapters, risk invariants, MCP, Postman builder, a real test culture) and a UI that mirrors that plumbing instead of the user's job. The user's job is: *"Tell me what changed in the APIs my customers use, whether it matters, and give me something I can say in a meeting."* Today the first screen answers "is sync healthy?", and the Inbox answers with 72,373 unreviewed rows.

My recommendation is to **stop adding capabilities for one phase** and make the existing intelligence layer trustworthy, findable and visible. Order of work: trust the feed, then simplify the IA, then triage, then briefs, then desktop and AI.

## 2. Evidence

### 2.1 Verified (read-only queries on `data/state.db`, code reads, screenshots)

| # | Finding | Evidence |
|---|---------|----------|
| E1 | The feed is about 96% non-signal. Of 72,373 change rows: 56,518 (78%) come from one `reparse` run (run 14, `origin: tool`); 6,607 (9%) from run 15, the first sync after it; 6,291 (9%) from the first-ever syncs (risk "unknown"); only 2,957 (4%) from normal incremental runs. | DB tallies; `runs.kind` for run 14 |
| E2 | The "May break" label is dominated by parser disagreement. 10,372 of 10,384 "potential breaking" rows are "status code removed". Run 14 pairs "- status code 201Created removed" with "+ status code 201" (8,548 each). | `risk_basis` tally; run 14 samples |
| E3 | Nothing in the Inbox reads `origin`. The tag is written at `pipeline/reparse.py:154`; `list_inbox` and `group_inbox` (`intel/inbox.py`) never filter on it, and sort risk first. The Inbox opens on "72373 changes" with "May break" Viewer rows on top. | `intel/inbox.py:48-142`; inbox screenshot |
| E4 | No change can open a real diff yet. 0 of 72,373 rows have `before_version_id` or `after_version_id`. Migration 008 was committed at 17:54 EDT on Oct 30; the newest run (44) started 13:19 EDT the same day. **No sync has run since the intelligence layer shipped.** | `git log`; DB |
| E5 | Stored evidence is the first 120 characters of a section. In 44% of "prose section changed" rows (47 of 106) before and after are identical. | `diff/engine.py:490-491`; DB |
| E6 | Nothing has been used: 0 reviewed, 0 watchlists, 0 mutes, 0 insights, 0 notification rules, 0 `changelog_entries`, 1 Postman collection. | DB |
| E7 | Run-together text in about 9% of notes (566 of 6,369), for example "Must beBearer`TOKEN`, where`TOKEN`is". Same family as "201Created". The Postman builder, MCP and search all inherit it. Likely site: text extraction in `parse/html_parser.py`; **root cause unconfirmed**. | vault grep |
| E8 | The weekly digest is a dump, not a brief. Run 44 lists 60 pages and 88 raw engine strings ("! prose section #root changed"), no risk labels, no excerpts, no summary, and the most meaningful item (Viewer v7.131 release notes) sits last. Template bug: "*New page*- New page discovered". | `vault/_Changes/…Run 44 Digest.md`; `render/templates/digest.md.j2` |
| E9 | The navigation has seven groups and 17 items, and six groups contain an item named like the group (Home/Home, Changes/Changes, Library/Library, Sources/Sources, Activity/Activity, Settings/Settings). "Sources" and "Domains" are separate entries; so are "Inbox" and "Changes", "Runs" and "Activity", and a global "Schedule" beside per-source schedules. The route `/vault` is labelled "Library". v4 spec M-1 and M-3 asked for one Domains entry and Inbox replacing Changes. | `layout/navConfig.tsx:33-105`; `App.tsx`; `34-ux-spec.md` M-1, M-3 |
| E10 | The home screen contradicts itself and is low on meaning. "Sources healthy 26 of 26" sits above a "Low success ratio · Success ratio 0%" badge. Next run reads "Not scheduled" (all 26 sources show "Not scheduled" on the domain page). An optional Neo4j banner sits above sync health. "Run sync" appears three times (header, rail, and again on the domain page as "Sync all"). | home and domain screenshots |
| E11 | Setup is heavy for the pilot persona: a fresh install has no schedule, so the app is not automatic until the user finds Schedule or per-source settings. | domain screenshot; `docs/guide` |

### 2.2 Not verified

- The frontend code audit, capability-to-UI gap analysis and plan-history audit **did not finish** (analysts were stopped when the session ended). Their areas below are my own reading of `navConfig.tsx`, `App.tsx`, three screenshots and the docs. Treat flow-level claims (step counts, keyboard coverage, accessibility, mobile) as hypotheses to confirm in P0.
- Whether the Viewer "SDK member removed" churn in run 44 is real documentation change or a parser artifact.
- Whether run 15's 6,607 rows are genuine upstream change.
- Whether a fresh sync now writes version links (the code exists at `store/db.py:504,1639`; it has not run on real data).
- The market research finished; its URLs are in the scratchpad report and cited below by pattern, not re-checked.

## 3. Principles

1. **The feed is a promise.** A row is shown only if it is upstream, explained and evidence-backed. Everything else is recorded but quiet.
2. **One question per screen.** Today answers "what do I need to know?" Library answers "what does the documentation say?" Sources answers "what am I watching and is it working?"
3. **Show the basis.** Every label carries its rule, detector and coverage on demand. Lean into the invariants already in `intel/risk.py`.
4. **Defaults over configuration.** A new user gets a working schedule, a sensible watchlist and a first brief with zero settings.
5. **Local-first stays.** No account, no cloud requirement. AI is off until a key is added and never sets `technical_risk`.
6. **Prove it.** Each phase has a gate that can fail (lessons.md, 2026-10-22).

## 4. Proposal

### P0: trust the feed (M, do first)

| ID | Change | Why |
|----|--------|-----|
| P0.1 | **Quarantine tool-origin and baseline rows.** Mark rows from `reparse`, first-ever syncs and parser-version bumps as `baseline` and exclude them from Inbox, counts, digests and notifications by default. Keep them reachable under "History". A one-time, reversible rehearsed migration (lesson 2026-10-22: dry run, backup, counts). | E1-E3 |
| P0.2 | **Run one real post-A6 sync as a validation gate** on a copy, and confirm version links, evidence and risk on the result. Record counts in the PR. | E4, E6 |
| P0.3 | **Real evidence.** Render before/after from stored versions as a word-level diff of the changed passage, with the section heading and a link to the live page. Never show two identical snippets (E5). | E4, E5 |
| P0.4 | **Roll up by page.** One row per page and run ("Viewing: 13 members added, 11 removed") that expands to members. Treat a mass add plus remove on one page as "restructured, review" rather than N "May break" rows. | E2, E8 |
| P0.5 | **Fix text extraction** (E7) and the status-code parse, then reparse **as a tagged baseline** so it cannot recreate E1. Add a golden test for glued words. | E2, E7 |
| P0.6 | **Home health sanity.** One definition of "healthy" shared by the KPI and the badge; "Not scheduled" becomes an action. | E10 |

**Gate:** after P0, a clean install's second sync produces an Inbox with only upstream rows, every row opens a real diff, and a new golden test fails if a reparse adds Inbox rows.

### P1: information architecture (M)

Five destinations, down from 17 items. Names are the user's words, in sentence case.

| Destination | Contains | Replaces |
|-------------|----------|----------|
| **Today** (home) | "Needs attention" tiered list, since-last-visit summary, deadlines, one primary action. Inbox is this screen's list, not a separate page. | Home, Inbox, Changes |
| **Library** | Notes (today's vault), Postman collections, briefs and insights as kinds of note | Library, Postman collections |
| **Sources** | Domains, sources, schedule, runs and health in one master-detail. Per-source schedule inherits from a single global default. | Domains, Sources, Runs, Activity, Schedule |
| **Explore** | Search, links, graph. Cypher and ontology live behind "Advanced" and the Neo4j feature flag. | Links, Search, Graph, Cypher, Ontology |
| **Settings** | Appearance, notifications, AI, workspace, advanced | Settings |

Supporting rules:
- **Activity becomes a tray, not a page.** The job tray and notifications menu already exist; "Runs" is a tab on a source or domain.
- **History** (all changes, filters, baselines) is a view inside Today, reached by a tab, not a separate nav item.
- Rename `/vault` to `/library` with the existing redirect pattern; keep legacy redirects.
- Ctrl K searches everything and runs commands ("Run sync", "Go to source…", "New brief").
- Remove duplicate "Run sync" buttons: one primary action per page.

**Gate:** a scripted journey reaches every feature in at most two navigation steps from Today, and the nav item count is at most six.

### P2: triage and "finding what matters" (M-L)

Based on the research's strongest, cheapest patterns:

1. **Tiers.** Needs review (potential breaking, deadlines, watched), Worth a look (additive in watched areas), Background (docs only). Counts shown, only the first tier expanded.
2. **Affects me.** A usage manifest (import a Postman collection, which the app already builds, or paste endpoints) marks changes that touch endpoints, scopes or SDK members the user actually uses. This is the largest single reduction in noise and is the TAS differentiator.
3. **Additive changes counted, not listed**, unless watched.
4. **Learnable keys with auto-advance**, snooze with typed dates, bulk "mark page reviewed", undo (the inbox already has j/k/s/r/d/i/o and Undo; add snooze and auto-advance).
5. **Catch me up.** One action that opens the top tier since the last visit and ends with "done".
6. **Explain the quiet.** A "Why is this hidden?" line and a "Muted (n)" counter; expiring mutes (already a data model feature).
7. **Label transparency.** Rule popover on every badge: the rule id, detector, what it cannot see. Later, a trust page with measured precision from the golden fixtures.

### P3: briefs, the TAS hero workflow (M)

1. **Customer brief:** pick customer or integration (a named set of sources, endpoints or a manifest) and a date ("since our last meeting"); get a one-page summary of changes that matter, grouped by API, each with a citation and a link to the evidence. Saved as a vault note under Library; exportable as Markdown and printable.
2. **Change receipts:** every brief line carries the page URL, version and evidence hash so claims can be checked.
3. **Weekly digest rebuilt on the same engine:** summary first, tiers, wikilinks to local notes, no raw engine strings (fixes E8).

### P4: setup weight (S-M)

1. **Works on first launch:** default weekly schedule on, APS preselected as the first domain, no Neo4j banner on Today (move to Settings, Advanced).
2. **One setup path:** a first-run checklist that ends at a first brief, not at a settings tour. Remove "Not scheduled" as a default state.
3. **Fewer settings:** group by outcome (Notifications, Appearance, AI, Workspace, Advanced). Hide Neo4j, Cypher and ontology unless enabled.
4. **Plain language errors** with one next action and "Copy diagnostics".

### P5: desktop (Tauri) affordances (M)

Verify against `desktop/src-tauri` first (analysis unfinished). Candidate list: tray with unread count and "Sync now"; OS notifications for the top tier only, with a daily quiet hour; autostart (the `schedule install` flow exists); single instance with focus; deep links (`apiripple://change/123`, `apiripple://brief/…`) so notifications open the right place; "Open in Obsidian" using the `obsidian://` scheme; update channel; offline behaviour that says "last synced 3 days ago".

### P6: optional AI, bring your own key (M)

Off by default; Settings holds one provider and key, stored in the OS keychain, never in `settings.yaml`. Scope for 1.0 of the feature:
1. **Brief drafting:** summarise the evidence of already-classified changes into prose, marked "Generated draft", each sentence linked to its evidence.
2. **"What does this mean for me?"** explanation of one change in context of the manifest.
3. **Ask the vault** with passage-level citations.

Guards (from the research): AI never sets risk; show what text was sent before the first call; log token use; fall back to the non-AI brief when no key is present.

### P7: dates and deadlines (S-M)

Extract effective dates (deprecations, sunsets, "will be removed on") with evidence into a deadline list on Today and an ICS feed. Nobody aggregates this across vendors, and it matches how TAS prepare customers.

### P8: visual and interaction polish (S, in parallel)

- One header pattern per page, one primary action.
- Dates relative with absolute tooltip; hide raw ids.
- Status never by colour alone (spec M-10); audit the ADSK Light theme with axe on every route.
- Density option for expert use; compact tables on Sources.
- Replace the empty right pane in Inbox ("Select a change, or press j") with the top item preselected.
- Mobile and narrow windows are low priority for a desktop-first app; keep them from breaking.

## 5. Phasing

| Phase | Content | Size | Exit gate |
|-------|---------|-----:|-----------|
| 1 | P0 | about 5 d | Golden two-run test; reparse cannot add Inbox rows; real post-A6 sync recorded |
| 2 | P1 and P4 | about 7 d | Nav at most six items; journey test; first-run reaches first brief |
| 3 | P2 and P8 | about 8 d | Inbox on real data shows under 200 open items; keyboard journey passes with mouse and keyboard |
| 4 | P3 and P7 | about 7 d | Brief generated offline from fixtures with citations |
| 5 | P5 | about 6 d | Notification deep link opens the right change in the packaged app |
| 6 | P6 | about 6 d | AI off by default; no key leaves the keychain; citations link to evidence |

Estimates are focused days for one developer including tests, and are rough.

## 6. What I would not do

- Add more source types or graph features before P0 is proven.
- Build team or server features; the pilot is single-user.
- Let AI classify risk.
- Spend effort on `llms.txt` beyond keeping it generated.
- Redesign the theme again; the ADSK schemes work. Fix hierarchy and copy instead.

## 7. Risks

| Risk | Mitigation |
|------|-----------|
| Quarantining rows hides real history | Reversible, counted, visible under History; rehearsed on a copy first |
| IA merge breaks deep links and e2e tests | Keep redirects; update journeys in the same change |
| "Affects me" needs a manifest users will not build | Start from the Postman collection the app already generates |
| Parser fix changes hashes and floods the feed | Land P0.1 first; reparse as baseline; pin hashes in a test (lesson 2026-10-31) |
| Estimates assume the unverified areas are as they look | Phase 1 starts with a short verification pass of the unfinished audits |

## 8. Questions for the owner

Answered 2026-11-01: quarantine as baseline, yes (D-11); customer is both (D-12); Claude API is fine (D-13); merge Inbox into Today, yes (D-14).

Still open, with the default I will use unless told otherwise:
1. **Brief output:** Markdown note only (default), or also PDF/Word or email text?
2. **Scheduling default:** weekly run, on by default after first launch (default), given fetch etiquette toward the APS CDN.
3. **Pilot:** who are the TAS users, and can a 30-minute interview about their meeting prep settle P2 and P3? Default: design from the owner's routine until then.
