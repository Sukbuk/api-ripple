# Troubleshooting

| Symptom | Check |
|---------|-------|
| The page is blank | The web bundle is missing. Run `cd web && npm install && npm run build`. |
| A source never fetches | Run **Check** and confirm each host is ticked. |
| "Contract analysis unavailable" | `oasdiff` is missing, the wrong version, or failed. The built-in result is still shown. |
| Inbox is empty after a sync | A first sync has nothing to compare. Run a second. |
| "Evidence unavailable" | The change was recorded before version links existed, or it came from a first run. |
| Another sync is already running | The lock names the process. If it is gone, the lock clears itself. |
| `serve` refuses to start | A non-loopback bind needs `APIRIPPLE_API_TOKEN`. |
| An insight refresh fails | The note has no APIRipple block. Do not delete the marker comments. |

Run `apiripple status` and `apiripple doctor` first and include their output in any report.

## Known limitations (alpha)

- Installers are **unsigned**. Windows SmartScreen and macOS Gatekeeper may warn; see [install.md](install.md).
- The loopback API has **no auth** unless you set `APIRIPPLE_API_TOKEN`. Do not bind to `0.0.0.0` without a token.
- **AI is off by default** and optional. When enabled, prompts may include change metadata and excerpts; nothing else leaves the machine except HTTP(S) fetches to hosts you allow in **Sources**.
- **Experimental** surfaces (briefs, customers, deadlines) require `feature_experimental: true` in settings.
- Auto-update is not shipped in alpha; upgrade by installing a newer release over the same workspace.

## Privacy (alpha pilot)

APIRipple stores documentation, diffs, and vault files **locally** under your workspace (`config/`, `data/`, `vault/`). Sync traffic goes only to Autodesk (or other) documentation URLs configured in `sources.yaml`. Optional AI providers send only the text you trigger from the UI. Diagnostics you export are local log excerpts unless you choose to share them.
