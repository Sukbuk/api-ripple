# Coaching decks

APIRipple can build **source-grounded PowerPoint decks** from synced HTTP endpoint documentation (ROADMAP §9).

## Enable the feature

1. Open **Settings → Sync & features**.
2. Turn on **Coaching decks** (`feature_coaching_decks`).
3. Reload the app if needed.

The Library nav shows **Coaching decks** when the flag is on.

## Workflow

1. **Library → Coaching decks → New deck**
2. Enter endpoint **page IDs** (same IDs used in Postman collections), or optionally pick a saved Postman collection for ordering.
3. Upload a `.pptx`, `.potx`, or `.zip` containing a single presentation (corporate templates supported; macros rejected).
4. **Preview outline** — slides are generated from stored docs; gaps are flagged instead of invented.
5. **Save**, then **Download PPTX** or a **ZIP bundle** (deck + Postman collection/environment when a collection is linked).

Template files are stored under your workspace `data/coaching/templates/`; metadata lives in SQLite.

## Security notes

- Secrets in examples are redacted in slide text.
- Macro-enabled packages are rejected.
- Zip uploads are size-capped and path-validated.