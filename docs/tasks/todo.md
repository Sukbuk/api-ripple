# tas-sync implementation tasks

## Plan items

- [x] Scaffold Python project, config, CLI, docs
- [x] Fetch layer (httpx, rate limit, conditional GET, retries)
- [x] SQLite store + raw HTML snapshots
- [x] TOC discovery + portal URL builder + doctor
- [x] HTML parser + structured models
- [x] Markdown render + vault emit + atomic swap
- [x] Semantic diff + weekly digest
- [x] SDK / OpenAPI tracking
- [x] Docker + cron
- [x] Obsidian dashboard templates
- [x] Tests + verification runs

## Dashboard + graph (2026-10-06)

- [x] Extraction taxonomy, resource-information parsing, cross-refs, SDK members
- [x] `tas-sync reparse` offline pipeline
- [x] Ontology registry + SQLite entities/edges + FTS5
- [x] `tas-sync graph rebuild` + exports
- [x] `tas-sync serve` FastAPI + APScheduler + React/Sigma UI

## Review

Implementation follows [docs/plan/SPEC.md](SPEC.md).

Verification (2026-10-05):

- `pytest`: 3 passed
- `tas-sync doctor`: 26/26 TOC sources OK
- `tas-sync run --source oauth_v2`: 63 pages; second run `304=63`
- `tas-sync run --source acc_v1`: 525 pages, 100% success (~2.4 min)
