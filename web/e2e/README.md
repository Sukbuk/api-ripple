# E2E / visual baseline

Playwright starts a **hermetic** API via `scripts/e2e_serve.py` (golden vault workspace, random/high port — never `:8765`).

```bash
cd web
npm run build   # required once so APIRipple can serve the SPA bundle
npx playwright install
npm run test:e2e
```

To hit the Vite dev server instead (proxies API to your local `:8765`):

```bash
PLAYWRIGHT_BASE_URL=http://127.0.0.1:5173 npm run test:e2e
```

Do not set `PLAYWRIGHT_BASE_URL` to port `8765`; the config refuses it to avoid touching a developer's live vault.
