# Security

tas-sync is designed for **local-first** use on a trusted machine. Treat the API token like a password.

## Reporting issues

Report suspected vulnerabilities to the repository maintainers privately. Do not open public issues for undisclosed security bugs.

## Defaults

- API binds to loopback by default (`ui_bind_host`).
- Host/Origin guards are always enabled unless explicitly disabled for tests.
- Fetch URLs are restricted to an allowlist (APS/CDN/GitHub/npm); private IP targets are blocked.
- Vault writes are limited to `.md` files under managed paths; path traversal is rejected.

## Production exposure

If you bind to a non-loopback address, set `TAS_API_TOKEN` and terminate TLS at a reverse proxy. Never commit tokens or `.env` files.
