# apiripple developer tasks (M5 DX)

set shell := ["powershell.exe", "-NoProfile", "-Command"]

test:
    pip install -e ".[dev]"
    pytest tests/ -q --ignore=tests/golden --ignore=tests/test_golden_corpus.py --ignore=tests/test_golden_sync_e2e.py --ignore=tests/test_golden_sync.py

lint:
    ruff check source tests

web:
    cd web; npm run typecheck; npm test; npm run build

serve:
    apiripple serve --open
