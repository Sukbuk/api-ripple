# Alpha pilot plan (D4)

Status: draft for v1.0.0-alpha.1 · Owner review required before inviting users.

## Participants

- **Target:** 3–5 TAS engineers who depend on APS HTTP docs weekly.
- **Profile:** Comfortable installing an unsigned desktop app; at least one Windows and one macOS arm64 user.
- **Out of scope for alpha:** Linux desktop (CI-only), Neo4j Enterprise, corporate code signing.

## Onboarding

1. Send the [install guide](install.md) and [getting started](getting-started.md) links.
2. Ask them to enable **two** sources first (ACC + Data Management recommended).
3. Keep **Experimental features** off unless they opt in for briefs/deadlines APIs.
4. Collect install friction in the first 10 minutes (SmartScreen, quarantine, vault path).

## Feedback channel

- **Primary:** GitHub Issues on the private repo (label `pilot-feedback`) or a shared Teams channel agreed with the owner.
- **Artifacts to request:** `docs/diagnostics` export from Settings → Maintenance, screenshot of Today feed after second sync, vault path (redacted if needed).

## 30-minute interview script

1. **Setup (5 min)** — Time to first sync? Any confusing steps in Get started / Sources?
2. **Today feed (10 min)** — Are changes understandable? Evidence sufficient? False positives?
3. **Library & vault (5 min)** — Obsidian workflow; note quality; folder layout.
4. **Trust (5 min)** — Would they act on a “breaking” label? What would make them distrust a row?
5. **Wrap (5 min)** — Daily vs weekly use? Missing integrations? Willingness to continue on beta?

## Go / no-go for beta

| Criterion | Go | No-go |
|-----------|----|-------|
| Clean install | ≥4/5 without file edits | ≥2 need manual yaml fixes |
| Today feed trust | ≥4/5 say rows are actionable | ≥3 report noise or missing evidence |
| Performance | First sync &lt; 25 min for 2 sources | Repeated crashes or hung jobs |
| Data safety | No vault loss on restart/upgrade | Any data loss incident |

Record outcomes in `docs/tasks/todo.md` review section with participant initials and dates (no PII in git).

## Known alpha limitations (point pilots here)

See [troubleshooting.md](troubleshooting.md) — unsigned builds, no auto-update (R2), loopback API without token, AI off by default.