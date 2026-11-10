# Distribution (v5)

Self-contained desktop, browser, native server, and Docker deployment for APIRipple.

## Why Tauri

Tauri v2 wraps the same OS webviews as pywebview but ships installers (NSIS/MSI, `.app`/`.dmg`, deb/rpm/AppImage), single-instance focus, autostart, and a tray-friendly lifecycle. The Python backend is frozen with PyInstaller **onedir** and spawned as a sidecar (not Tauri `externalBin` onefile) to avoid slow startup and antivirus false positives.

## Sidecar contract

The desktop shell starts (or attaches to) a loopback server:

```
apiripple serve --headless --host 127.0.0.1 --port 0 --emit-ready --exit-on-stdin-eof --parent-pid <shell-pid>
```

When bound, the backend prints:

```
APIRIPPLE_READY port=<n>
```

Shutdown: close the sidecar stdin pipe, wait up to 15s, then kill. If the shell dies, `--parent-pid` stops the backend.

Attach: `GET http://127.0.0.1:8765/healthz` — if OK, no second scheduler is started.

## Desktop UX (no external console)

- **Release** Tauri builds use the Windows GUI subsystem (`windows_subsystem = "windows"`) — only the main window is shown. The PyInstaller sidecar is spawned with `CREATE_NO_WINDOW` and `console=False` in the window flavor build.
- **Debug** Tauri builds may still open a terminal for the Rust shell; use the in-app **diagnostics log** (dashboard **Logs** button or **Ctrl+Shift+J**) instead of relying on that console for API output.
- End users should start the packaged **desktop app**, not the bundled `backend/apiripple.exe` directly (browser flavor keeps a console for CLI use).

The dashboard polls `GET /api/system/logs/recent` for a ring buffer of recent log lines (same auth as other `/api/*` routes). Full history remains in `data/logs/apiripple.log`.

## Build flavors

| Flavor | Artifact | Default launch |
|--------|----------|----------------|
| `window` | Tauri installer + bundled `resources/backend/` | Tauri shell |
| `browser` | Zip/tar.gz of PyInstaller onedir | `apiripple serve --open` |

`build_info.json` records `default_shell` and version. Override at runtime with `APIRIPPLE_SHELL` or `apiripple desktop --shell browser`.

## Native server

`apiripple schedule install` (per-user) or `apiripple schedule install --system` (boot-level with explicit `APIRIPPLE_*_DIR` paths in the unit).

## Docker

- Image: `ghcr.io/<owner>/apiripple:latest`
- Neo4j: `docker compose --profile graph up`
- Host Obsidian: bind-mount vault (see commented line in `docker/docker-compose.yml`)

## Corporate builds

Set `CARGO_HTTP_CAINFO` to a PEM bundle (see `docker/export-corporate-ca.ps1`). Use `cargo vendor` or an internal crates mirror if crates.io is blocked.

## Unsigned installs

- **Windows:** SmartScreen → More info → Run anyway
- **macOS:** Right-click → Open, or `xattr -dr com.apple.quarantine /Applications/APIRipple.app`
