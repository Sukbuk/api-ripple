# apiripple developer tasks (M5 DX)

set shell := ["powershell.exe", "-NoProfile", "-Command"]

test:
    pip install -e ".[dev]"
    pytest tests/ -q

lint:
    ruff check source tests

web:
    cd web; npm run typecheck; npm test; npm run build

serve:
    apiripple serve --open
