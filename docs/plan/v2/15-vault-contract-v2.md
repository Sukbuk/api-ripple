# 15 — Vault contract v2 (reference)

Status: **in progress (R1)** · Canonical detail: [11-target-architecture.md §3](11-target-architecture.md#3-vault-contract-v2).

## Paths (unchanged layout)

- Notes: `APS/{api_title}/{breadcrumb…}/{name}.md`
- MOC: `APS/{api_title}/_{slug}.md`
- Tool folders: `APS/`, `_Changes/` (append-only digests), `_Dashboards/`, `_Meta/`
- Removed (R2+): `_Archive/APS/…` with `status: removed`

## Frontmatter (parity + v2)

Existing keys remain. **New:** `page_id` — stable `{source_id}:{url_path/chain}` (never the CDN build slug).

## Body fidelity (R1 parser/renderer targets)

- Prose and HTTP fields stored in full `documents.model_json` (incl. `prose_markdown`)
- Text extraction uses spaced node text; status rows like `201 Created`
- Table cells: escape `|`, newlines, angle brackets (R1 ongoing)
- Links/images: portal wikilinks + CDN image URLs (R1 ongoing)

## Versioning

- `page_versions` created only when **normalized** content changes (CDN build slug stripped from comparison)
- `PARSER_VERSION` / `RENDER_VERSION` in `tas_sync.pipeline.constants`

## Golden tests

Recorded fixtures under `tests/golden/` and `tests/fixtures/`; scenarios in [14-roadmap.md](14-roadmap.md) R1 exit.
