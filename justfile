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

dev:
    $env:APIRIPPLE_ALLOW_DEV_ORIGIN='1'; Start-Process powershell -ArgumentList '-NoProfile','-Command','cd web; npm run dev'; apiripple serve --port 8765

sandbox:
    python scripts/e2e_serve.py --port 8766

desktop-dev:
    $env:APIRIPPLE_ALLOW_DEV_ORIGIN='1'; Start-Process powershell -ArgumentList '-NoProfile','-Command','cd web; npm run dev'; Start-Process powershell -ArgumentList '-NoProfile','-Command','apiripple serve --port 8765'; $env:APIRIPPLE_DESKTOP_URL='http://localhost:5173/'; cd desktop; cargo tauri dev --manifest-path src-tauri/Cargo.toml --config src-tauri/tauri.dev.conf.json

desktop-sandbox:
    $env:APIRIPPLE_DESKTOP_URL='http://127.0.0.1:8766/'; just sandbox
