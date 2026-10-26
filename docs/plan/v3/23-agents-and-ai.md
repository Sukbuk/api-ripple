# 23 — Agents and AI: MCP server, agent exports, optional LLM features, hybrid search

Status: **proposed** · Decision D-3: AI is **opt-in, any provider, off by default**.
Background and references: [findings/research-landscape.md](findings/research-landscape.md) (IDEA-2, 4, 7, 14, 19).

## 1. Why this matters for tas-sync

APS now publishes an official agent skill that fetches **current** doc pages from the same CDN tas-sync uses. That makes "read the current page" a commodity. What no official channel offers today is **history and change awareness**: what changed since my last release, what is breaking, which endpoints need scope X, what an SDK release maps to. tas-sync already has that data. Exposing it to agents (Claude Code, GitHub Copilot, Cursor) is the highest-leverage differentiator in this plan, and it needs **no LLM inside tas-sync**.

Order of delivery:

1. MCP server (retrieval only; no model calls).
2. Agent exports (`llms.txt`, `llms-full.txt`, `SKILL.md`).
3. Hybrid search (local; no egress).
4. Optional LLM features (provider-agnostic; off by default).

Items 1–3 are useful to every user. Item 4 is for users whose organisation allows an AI provider.

## 2. MCP server

### 2.1 Shape

- **Transports:**
  - `tas-sync mcp` (stdio) for IDE agents.
  - Streamable HTTP mounted at `/mcp` in the existing app, behind the same request guard and auth as the REST API. Invalid Origin ⇒ 403, as the MCP spec requires.
- **SDK:** the official MCP Python SDK. ⚠ Confirm the current major version and supported protocol revisions at implementation time; research found a v2 SDK supporting 2025-11-25 and 2026-07-28. Pin it in the `[mcp]` extra.
- **Design rules:**
  - Read-only.
  - Stateless (explicit handles: `page_id`, `run_id`, cursors).
  - Every tool takes `max_tokens` and truncates with a continuation cursor.
  - No elicitation or sampling, so it works with stateless clients.
  - All tools call the same services as REST ([21 §3](21-target-architecture.md#3-layered-view)), so MCP can't drift from the UI.

### 2.2 Tools

| Tool | Input | Output |
|------|-------|--------|
| `search_docs` | `query`, `api?`, `kind?`, `limit`, `max_tokens` | Ranked hits: `page_id`, title, API, kind, snippet, `portal_url`, `note_path` |
| `get_page` | `page_id` \| `url` \| `note_path`, `section?`, `version?` | Generated-region Markdown + key frontmatter (never the user region unless `include_user_notes=true` and enabled in settings) |
| `get_endpoint` | `method` + `path` (template-normalised) | Structured `Operation` (params, body, responses, scopes) + provenance (docs and/or spec) |
| `list_apis` | — | `source_id`, title, page counts, last synced, last changed |
| `list_changes` | `since?` (date \| run), `api?`, `severity?`, `category?`, `cursor?` | Change items with before/after values and links |
| `diff_page` | `page_id`, `from?`, `to?`, `mode=semantic\|text` | Semantic items or a unified diff |
| `find_by_scope` | `scope` (e.g. `data:read`) | Endpoints requiring it (from the relations layer) |
| `resolve_url` | portal or CDN URL | `page_id`, scope kind, note path |
| `sdk_releases` | `package?`, `since?` | Releases mapped to APIs (after SDK tracking v2) |

Resources: `tas://page/{page_id}`, `tas://api/{source_id}/llms-full.txt`, `tas://changes/{run_id}`.
Prompts: `breaking-changes-since`, `migrate-endpoint`.

### 2.3 Packaging and setup

- Settings → **Agents** tab: an on/off switch, a copy-paste config snippet for Claude Code, VS Code (Copilot) and Cursor, a "test connection" button, and the list of tools exposed.
- A `server.json` manifest for MCP registries, declaring the external domains tas-sync contacts. This follows the APS Marketplace publisher guide's disclosure rules.
- A Claude Code plugin/skill snippet that points at the local MCP server.

### 2.4 Exit criteria

- Golden tests call each tool through an in-process client and compare against REST responses for the same query.
- An agent session in Claude Code answers three scripted questions correctly from a seeded vault:
  - "what changed in ACC issues since run N"
  - "which endpoints need `data:write`"
  - "show the diff for POST assets-batch-create"
- Origin and auth tests pass for the HTTP transport.

## 3. Agent exports (derived sinks)

| Output | Content | Where |
|--------|---------|-------|
| `llms.txt` | Spec-compliant index: per-API sections linking to per-API files | `/llms.txt` and `<vault>/_Exports/llms/` |
| `llms-full.txt` per API | Concatenated generated regions, current version, stable ordering | Same |
| `llms-changes.txt` | Last N runs' change items in plain text | Same |
| `SKILL.md` bundle | Agent skill that routes to local files or the MCP server and explains the frontmatter keys and folder layout | `<workspace>/exports/skill/` |

These come from the `llms` and `skill` sinks ([21 §7](21-target-architecture.md#7-outputs-the-sink-contract)), are regenerated after every successful run, and are byte-stable when nothing changed (a golden test). The value of `llms.txt` for web crawlers is debated. It is cheap to produce and useful for local agents, so don't over-invest.

## 4. Hybrid local search

- **Baseline (core):** SQLite FTS5 over note titles, headings and bodies, with chunking by heading and filters (API, kind, severity, changed-since). This replaces the three disconnected search surfaces in the UI (FE-16) and fixes the 5-note index (VAULT-11).
- **Optional `[search]` extra:** local embeddings (fastembed with a small CPU model, about 67 MB) stored as BLOBs in SQLite.
  - Retrieval: cosine similarity in numpy at this corpus size (about 6–7k notes, under 100k chunks), with sqlite-vec optional later.
  - Fusion: Reciprocal Rank Fusion with BM25.
  - Privacy: nothing leaves the machine.
  - Offline: an offline model path setting for locked-down networks.
- **Consumers:** UI search and Quick Open, MCP `search_docs`, and the Q&A feature (§5).
- **Exit:** on a labelled query set of 30 realistic questions (e.g. "upload a large file to OSS", "webhook for issue created", "scope for model derivative"), hybrid nDCG@10 ≥ FTS-only, and p95 latency < 300 ms on the real-size vault.

## 5. Optional LLM features (off by default)

### 5.1 Provider interface

```python
class LLMProvider(Protocol):
    def complete(self, *, system: str, messages: list[Msg], max_tokens: int,
                 json_schema: dict | None = None) -> LLMResult  # text, usage, model, cached
```

- **Implementations use `httpx` only** (already a dependency, so there is no new SDK supply-chain surface):
  - `openai_compatible`: `base_url`, model, headers. This covers OpenAI-compatible gateways and local servers such as Ollama or LM Studio. ⚠ Verify each target's compatibility at implementation time.
  - `anthropic`: Messages API.
- **Dependency rule:** do **not** add LLM proxy or aggregator libraries as dependencies. Research found reported 2026 supply-chain compromises of one popular proxy (⚠ secondary sources; re-check). The thin httpx clients make that class of risk unnecessary.

### 5.2 Use cases

| Feature | Input sent to the model | Output and where it lands |
|---------|------------------------|---------------------------|
| Run summary ("what changed this week") | Structured change items only (category, path, before/after, severity), not raw pages | "AI summary" section of the digest note and the notification body, labelled `ai_generated: true`, **outside** protected generated regions |
| Breaking-change explainer + migration checklist | One change item + the endpoint's current `Operation` | Changes detail panel; copyable |
| Q&A with citations | Top-k hybrid-search chunks (public doc content) | Answer panel; every claim cites `page_id`/URL; refuses when retrieval is empty |
| Digest titles (optional) | Change counts by API | Digest headline |

### 5.3 Guardrails

- **Off by default.** Enabling requires choosing a provider in Settings → AI, which shows exactly what data classes are sent.
- **Data classes:** only public APS doc content and change items by default. User regions and user notes are never sent unless a separate opt-in is enabled.
- **Approved providers only:** the setting text reminds users to use providers approved by their organisation. An allowlist of provider base URLs can be set by config file only (not by API).
- **Cost control:** a per-run token budget and a hard monthly cap. Over budget ⇒ the feature is skipped with a visible notice, never a failed run.
- **Caching:** responses are cached by (model, prompt-template version, input hash), so re-runs cost nothing.
- **Versioned prompt templates** live in package data. Outputs record the model and template version.
- **Audit log:** metadata only (time, feature, model, tokens, cost), viewable in Settings.
- **Failure isolation:** any provider error ⇒ warning; the sync outcome is unaffected (INV-7 spirit).
- **Offline mode** hides the features.

### 5.4 Exit criteria

- With AI off, no outbound request is made to any LLM host. This is a test with a socket guard.
- With AI on and a fake provider:
  - summaries are generated from change items only (asserted on the request payload);
  - they are cached;
  - they land outside generated regions;
  - the budget stops calls when exceeded.
- Q&A answers always contain at least one citation that resolves to an existing note.

## 6. Later (not scheduled)

- **MCP Apps** interactive diff view inside chat clients (IDEA-19), once client support settles.
- **"What breaks for me"**: watchlists plus an optional local, read-only code scan for APS hosts and SDK package references (IDEA-13). Watchlists themselves are scheduled with notifications ([25](25-roadmap.md)).
