# Contributing

## Setup

```bash
pip install -e ".[dev]"
cd web && npm ci && npm run build
pytest tests/ -q --ignore=tests/golden
```

## Conventions

- Python: `ruff check source tests`
- Web: `npm run typecheck && npm test && npm run build`
- Plan changes in `docs/plan/`; track delivery in `docs/tasks/todo.md`

## Pull requests

- Keep diffs focused; link to finding IDs from `docs/plan/v3/findings/` when fixing audit items.
- Update `web/openapi.json` when API shapes change (`npm run generate:api`).
