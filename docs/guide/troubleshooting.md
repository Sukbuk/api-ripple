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
