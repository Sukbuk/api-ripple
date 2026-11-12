# Agents

APIRipple exposes a read-only MCP server so an agent can answer questions with citations.

- **stdio**: `apiripple mcp`
- **HTTP**: `POST /mcp` on the running app, with the same token rules as the API.

Tools: `search_docs`, `get_document`, `get_endpoint`, `list_domains`, `list_sources`,
`list_changes` (with risk and evidence), `diff_document`, `find_by_scope`, `resolve_url`, and
`build_postman_collection` (returns a [Postman collection](postman-collections.md) and environment
for up to 100 endpoint page ids; it saves nothing). No tool writes to the database or the vault. No tool contacts a language model.

`apiripple llms --domain <id> --out <folder>` writes `llms.txt`, `llms-full.txt` and
`llms-changes.txt`. The same files are served at `/api/registry/domains/<id>/llms.txt`.

MCP also exposes **prompts** (`brief_draft`, `change_explain`, `vault_ask`) that mirror in-app AI
tasks. Use them with Claude Code and the tools above — no API key inside APIRipple. See
[ai-providers.md](ai-providers.md) for corporate CLI and BYOK setup.
