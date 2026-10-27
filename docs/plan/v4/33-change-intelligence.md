# 33: Change intelligence: changes, risk, evidence, review

Status: **proposed** · Builds on [v3/21 §diff rules](../v3/21-target-architecture.md), v3 M6 (`notify/`, migration 006), and Copilot `CHANGE_INTELLIGENCE`, `TAS_WORKFLOWS` and `BUILD_VS_INTEGRATE`
Decisions in scope: D-3 (AI opt-in), D-5 (insights are notes), D-7 (evolve `changes`)

## 1. Layering

```text
artifact (HTML | OpenAPI | TOC | feed)            immutable raw, content-addressed
 → Document version (page_versions)               normalized, hashed
 → detector output (aps rules | openapi native | oasdiff | text | feed)
 → change row: operation + technical_risk + evidence + provenance
 → relevance (watchlists, derived at query time)
 → review state (local: new | saved | reviewed | dismissed)
 → optional insight note in the vault (authored interpretation)
 → outputs: inbox, digest, webhook, feed, MCP list_changes
```

None of these fields is overloaded. Operation says what happened, risk says what the detector **proved**, relevance says who cares, and review says what the user did.

## 2. Risk semantics (Copilot, kept verbatim in spirit)

| `technical_risk` | Allowed basis | UI label |
|------------------|---------------|----------|
| `breaking` | A structured contract rule with before and after versions and a rule ID (oasdiff `ERR`, or a native OpenAPI rule validated in golden fixtures) | "Breaking", with a rule link |
| `potential_breaking` | A structured rule warning (oasdiff `WARN`, or the APS rule "required param added") | "May break" |
| `non_breaking` | A structured, non-breaking difference | "Compatible" |
| `docs_only` | Prose, example or HTML change with no contract classification | "Docs" |
| `unknown` | Detector unavailable or evidence incomplete | "Unclassified" |

- **CI-INV-1:** generic HTML and `url_list` changes can **never** be `breaking`. A test enforces zero unsupported `breaking` labels across the golden fixtures.
- **CI-INV-2:** labels always pair an icon with text, never colour alone.
- **APS today:** `diff/engine.py` produces `add/remove/change/info` with free-form severity. Map these to `operation`. Map endpoint and parameter rules to `potential_breaking`/`non_breaking` only where the rule table in v3/21 says so; everything else is `unknown` or `docs_only`.

## 3. Detectors and build versus integrate

| Detector | Applies to | Approach | Fallback |
|----------|------------|----------|----------|
| APS semantic | `aps_toc` | Existing `diff_documents`, moved to the `aps` rule set | — |
| OpenAPI native | `openapi` | Operation-level diff on Documents: method and path, params with required flag, request and response schemas (shallow), security scopes | Always available; `risk=unknown` for anything a rule doesn't cover |
| **oasdiff** (optional) | `openapi` | Pinned local binary on the two **local** spec snapshots. Spawned with an argument array (no shell), a timeout and an output cap, external refs off, no share flags. Its JSON output is parsed by a version-checked adapter. | If missing or failed: native result plus an "Contract analysis unavailable" notice. **Never "no changes".** |
| Text | `url_list`, guides | Normalized blocks (headings, paragraphs, code); boilerplate filters are visible and editable | — |
| Feed | `feed` | Release and changelog entries become events; risk `unknown` unless the entry links to a contract diff | — |
| Docs-vs-spec drift (v3 M8) | A domain with both a docs source and a spec source | Operations present in one source but not the other, and parameter mismatches | Report only; no risk claim |

The oasdiff proof of concept gate is kept from Copilot: 10–20 fixture pairs, local-only behaviour, the licence recorded, and at least one colleague OS tested.

## 4. Schema: evolve `changes` (D-7)

Migration `008_change_intel.sql`:

```sql
ALTER TABLE changes ADD COLUMN source_id TEXT;            -- backfilled via page_registry.page_key
ALTER TABLE changes ADD COLUMN operation TEXT;            -- added | modified | removed | info
ALTER TABLE changes ADD COLUMN technical_risk TEXT NOT NULL DEFAULT 'unknown';
ALTER TABLE changes ADD COLUMN risk_basis TEXT;           -- 'oasdiff:<rule>' | 'aps:<rule>' | 'native:<rule>'
ALTER TABLE changes ADD COLUMN detector TEXT;             -- 'aps@3' | 'oasdiff@1.x' | 'text@1'
ALTER TABLE changes ADD COLUMN entity_ref TEXT;           -- 'GET /v1/items' | scope | heading path
ALTER TABLE changes ADD COLUMN field_path TEXT;
ALTER TABLE changes ADD COLUMN before_version_id INTEGER; -- page_versions.id (evidence)
ALTER TABLE changes ADD COLUMN after_version_id INTEGER;
ALTER TABLE changes ADD COLUMN fingerprint TEXT;          -- detector-independent, for grouping
ALTER TABLE changes ADD COLUMN review_status TEXT NOT NULL DEFAULT 'new';
ALTER TABLE changes ADD COLUMN review_reason TEXT;        -- boilerplate | irrelevant | duplicate | needs_evidence
ALTER TABLE changes ADD COLUMN reviewed_at TEXT;
ALTER TABLE changes ADD COLUMN insight_note TEXT;         -- vault path, if an insight exists
CREATE INDEX idx_changes_scope ON changes(source_id, technical_risk, review_status, id DESC);
CREATE UNIQUE INDEX idx_changes_occurrence ON changes(fingerprint, before_version_id, after_version_id);
```

- **CI-INV-3:** re-scanning the same pair of versions never duplicates a row (the unique index).
- **CI-INV-4:** if a change has no `before_version_id` because of retention, a parser failure or a first run, it shows "Evidence unavailable". The prior text is never reconstructed.
- Legacy rows keep `detail_json` and are backfilled with `operation` from `change_type`, `technical_risk='unknown'` and `source_id` via `page_key`.

## 5. Watchlists (generalize the M6 `watchlist_items`)

```sql
CREATE TABLE watchlists (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
  rules_json TEXT NOT NULL,      -- {domains:[], sources:[], path_prefixes:[], methods:[], scopes:[], tags:[], risks:[], ops:[]}
  last_seen_change_id INTEGER, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
```

- Matching is deterministic and done in SQL plus Python over indexed columns. Regex is allowed only with a length cap and no backtracking (`re2` if available, otherwise prefix and glob only).
- A watchlist **never** affects fetching or history. Deleting one deletes nothing else.
- Existing `watchlist_items` rows migrate into a default "My watchlist". `notification_rules` gain an optional `watchlist_id`, so the rule "Breaking or may break in watchlist X → Teams webhook" is one row.
- Unread count per watchlist is `changes.id > last_seen_change_id`, which drives sidebar badges.

## 6. Review inbox (Copilot W2)

- **Default sort** (deterministic, inspectable):
  1. unreviewed in the selected watchlist,
  2. `breaking`, then `potential_breaking`,
  3. saved,
  4. newest.
- **Grouping:** changes from the same run, source and fingerprint family collapse into a group, for example "12 guide edits in Data Management". Drill-down shows every row; nothing is discarded.
- **Actions:**
  - Save
  - Mark reviewed
  - Dismiss, with a reason
  - Undo
  - Create insight
  - Mute this page or rule for N days, with a visible scope and an expiry; never a permanent hidden filter
- **Keyboard:** `j`/`k` to move, `s` save, `r` reviewed, `d` dismiss, `i` insight, `o` open evidence.

## 7. Insight notes (replaces Copilot knowledge cards, D-5)

"Create insight" writes `vault/<Domain>/_Insights/<yyyy-mm-dd> <title>.md`:

```markdown
---
type: insight
status: draft            # draft → reviewed only by explicit user action
author: <local profile display name>
changes: [<change ids>]
sources: [<source ids>]
source_urls: [https://…]
tags: []
---
<!-- apiripple:begin v=1 sha=… -->
## Observed
- Security requirement for `POST /authentication/v2/token` changed: scope `data:read` → `data:read data:write`
- Evidence: version 41 → 42 · detector aps@3 · rule aps:security_scope_changed · [source](https://…)
<!-- apiripple:end -->

## Interpretation
## Follow-up
```

- The tool-owned block holds the facts. The user-owned sections hold the interpretation. The existing protected-region writer guarantees that a later sync never overwrites the interpretation.
- "Reviewed" means the author checked the source and the wording. It isn't approval or verification of customer impact. The UI says so.
- **Brief (Copilot W4):** `Prepare brief` asks for a watchlist and a date range, lets the user pick changes and insights, then exports one Markdown file. It works offline and auto-fills no customer data.

## 8. Notifications and outputs

These build on `notify/hub.py` (in-app plus signed webhooks):

| Event | Default |
|-------|---------|
| `changes.breaking` | On (in-app) |
| `changes.watchlist` | Off |
| `run.failed` | On |
| `source.stale` | On |
| `digest.weekly` | Off |

- The Teams channel is an incoming-webhook card formatter. Apprise stays optional.
- Every payload carries change IDs, risk, basis and evidence URLs, with no note content.
- MCP `list_changes` and `diff_page` (A7) return the same fields, so an agent sees exactly what the inbox shows.

## 9. Optional AI (D-3, unchanged)

- Off by default. Draft summaries of a change group are labelled **"Generated draft"**. They go into the insight's user-owned section only after the user accepts them.
- Every AI-generated sentence cites change IDs.
- Out of scope until after the A8 pilot.

## 10. Measuring it (from Copilot `PRODUCT_VALIDATION`)

The frozen fixture set has **30 labelled events** across APS, OpenAPI, HTML and failures, with two labellers. It reports:

- inbox precision and recall;
- the false breaking count (target **0**);
- duplicate noise;
- time to evidence;
- time to insight.

The labelled events are `tests/fixtures/intel/`, and a CI job prints the metrics. A drop below baseline fails the build.
