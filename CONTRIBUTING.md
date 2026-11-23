# Contributing

## Developer install

Python 3.11+ and Node 22+.

```bash
git clone https://github.com/Sukbuk/api-ripple.git
cd api-ripple
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
npm --prefix web ci && npm --prefix web run build
apiripple init --workspace ./apiripple-workspace
apiripple serve --open
```

Optional desktop shell (Rust toolchain):

```bash
cd desktop && npm ci && npm run tauri dev
```

Verify:

```bash
pytest tests/ -q --ignore=tests/golden
npm --prefix web run typecheck && npm --prefix web test
```

## Conventions

- Python: `ruff check source tests`
- Web: `npm run typecheck && npm test && npm run build`
- Plan changes in `docs/plan/`; track delivery in `docs/tasks/todo.md`

## Pull requests

- Keep diffs focused; link to finding IDs from `docs/plan/v3/findings/` when fixing audit items.
- Update `web/openapi.json` when API shapes change (`npm run generate:api`).
