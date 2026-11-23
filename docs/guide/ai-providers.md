# AI providers

APIRipple optional AI is off by default (`feature_ai` in settings). When enabled, choose a provider in **Settings → AI**.

## Modes

| Provider | Auth | Best for |
|----------|------|----------|
| **Claude Code CLI** (`claude_cli`) | Corporate SSO session for `claude` on `PATH` | Managed laptops without BYOK API keys |
| **Anthropic API** (`anthropic_api`) | `APIRIPPLE_ANTHROPIC_API_KEY` in the environment | CI, automation, users with a personal or project key |
| **Off** | — | Default; use offline briefs and the read-only MCP server |

## Spike notes (2026-11-11)

On a developer machine with Claude Code 2.1.x installed:

- `claude --version` and `claude -p "…" --output-format json` succeed when the CLI is on `PATH`.
- JSON responses include a `result` field (plain text on success).
- Large prompts should use `--system-prompt-file` rather than argv (OS command-line limits).
- Model availability depends on the corporate plan; set `ai_model` in settings when the default model is not entitled.

## Data sent to the model

Public APS documentation excerpts, change metadata, and unified diff excerpts. With a customer selected, the customer name and manifest scope JSON are included. User-authored vault regions are never sent unless a future opt-in exists.

Generated text is always marked as draft. APIRipple never uses AI to set `technical_risk`.

## Claude Code + MCP (no in-app LLM)

```bash
claude mcp add --transport stdio apiripple -- apiripple mcp
```

If the HTTP API uses a token, add it to the MCP client config the same way as the web UI sign-in gate describes.
