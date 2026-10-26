# Research — Landscape, APS specifics & ideas

> Source: v3 research, 2026-10-21. ⚠ = secondary source or fast-moving fact; verify before relying.
> Public web research only; no repo content was sent externally. "(re-checked 2026-10-21 ✓/✗)" marks claims verified again against the primary source while this document was curated.

Framing decisions already taken:
- **D-local:** local-first and single-user now, with seams left open for a team server later.
- **D-agnostic:** "agnostic" mainly means pluggable **sources** (beyond the APS CDN) and pluggable **outputs** (beyond Obsidian). Agnosticism about notifiers and AI providers is secondary.
- **D-AI:** AI is opt-in, off by default, and works with any provider. It covers an MCP server for agents plus optional LLM summaries and Q&A.

## Summary

- **Fetching the current page is now a commodity; tas-sync wins on history.** APS's *APS Docs skill* (8 Jun 2026) and `aps-docs-portal` teach agents to read the same CDN (`developer.doc.config.autodesk.com/bPlouYTd/{source_id}.json`, `developer.doc.autodesk.com/bPlouYTd/{source}`). Their 26-ID routing table matches our `sources.yaml` 1:1. What the skill lacks: **versions, semantic diffs, alerts, offline search, a curated vault, and agent access to them.**
- **There is no official APS developer-docs MCP server.** Autodesk's MCP servers cover products only, and APS ships samples. A local, change-aware MCP server (IDEA-2) is the top differentiator and needs no LLM (D-AI).
- **OpenAPI specs are the first non-CDN source (D-agnostic).** `aps-sdk-openapi` (7 areas, Apache-2.0) forces the source seam into existence. It also unlocks oasdiff-grade breaking rules and a docs-vs-spec drift report (IDEA-8, IDEA-12).
- **Obsidian becomes the first of several sinks.** The others: a Markdown tree for static site generators, JSONL, `llms.txt`/`llms-full.txt`, a SKILL.md bundle, and docs-derived OpenAPI (IDEA-4/15/17). The v2 stages (discover → fetch → parse → version → diff → render → vault) already mark the seams.
- **Notifications are the biggest gap compared with peers** (Bump.sh, changedetection.io, urlwatch). Use Apprise plus Standard Webhooks plus Atom/JSON feeds (IDEA-1). Teams connectors are gone, so only Workflows URLs work.
- **Obsidian-native output no longer needs plugins.** Bases replaces Dataview, and property types are vault-wide per key, so frontmatter must be type-stable (IDEA-10).
- **Local hybrid search fits D-local.** FTS5 BM25 plus fastembed CPU vectors via RRF, with numpy at our scale and no egress (IDEA-7). It serves the UI, MCP and Q&A.
- **MCP 2026-07-28 is stateless.** Build on Python SDK v2, which serves both the old and new revisions, and keep tools stateless.
- **Keep the optional LLM layer thin.** Use `httpx` against OpenAI-compatible and Anthropic endpoints. **Never LiteLLM** (compromised twice in 2026, the second time on 21 Oct). Hash-lock dependencies (IDEA-5, IDEA-14).

## Landscape

### A. Site/docs → Markdown

| Tool | What it does | Licence | Verdict | URL |
|---|---|---|---|---|
| Current stack (selectolax + markdownify) | Structured APS parser plus HTML→MD. For APS reference pages (params, bodies, scopes) it beats generic extraction | — | **Keep** for APS | — |
| crawl4ai | Playwright crawler that outputs LLM-ready Markdown. v0.9.5 (14 Oct 2026). The APS CDN is static, so we don't need a browser for it | Apache-2.0 (attribution requested) | **Integrate later** as an optional extra for JS-rendered generic sites | https://github.com/unclecode/crawl4AI · https://pypi.org/project/Crawl4AI/ |
| Firecrawl | Scrape/crawl/map/search API with Markdown output. The self-hosted version lacks the proprietary "Fire Engine" ⚠ | AGPL-3.0 core, MIT SDKs | **Ignore**. At most, call it as a separately deployed service | https://github.com/firecrawl/firecrawl |
| Trafilatura | Extracts a page's main content to Markdown, with readability/jusText fallbacks; docs v2.3.1. No browser needed | Apache-2.0 since 1.8.0 (earlier GPLv3+) | **Borrow** for the generic `html_site` adapter (IDEA-20) | https://trafilatura.readthedocs.io/ · https://pypi.org/project/trafilatura/ |
| Jina Reader / ReaderLM-v2 | Service that turns a URL into Markdown, plus a small HTML→MD model. Jina has been owned by Elastic since Oct 2025 ⚠ | Code Apache-2.0; **model CC-BY-NC-4.0** | **Ignore** (licence risk, external dependency) | https://github.com/jina-ai/reader · https://jina.ai/models/ReaderLM-v2/ |
| markitdown (Microsoft) | Converts many formats to Markdown; for HTML it wraps markdownify ⚠ | MIT ⚠ | **Ignore** (only useful for PDF/DOCX attachments) | https://thunderbit.com/blog/markitdown-review |
| html-to-markdown | Newer, faster markdownify-style converter ⚠ | ⚠ | **Evaluate** against the golden corpus if markdownify becomes a limit | https://www.glukhov.org/documentation-tools/markdown/convert-html-to-markdown-in-python/ |
| gpt-crawler | Crawls a site into a JSON knowledge file for GPTs; v1.5.1; no diffing or versioning | ISC | **Ignore** | https://github.com/BuilderIO/gpt-crawler |

### B. API change tracking & breaking-change classification

| Tool / standard | What it does | Licence | Verdict | URL |
|---|---|---|---|---|
| oasdiff | Commands `breaking`, `changelog`, `diff`, `summary`. Compares files, URLs or git revisions and outputs html/json/md/text/yaml. v1.32.x added 56 checks and one severity model. Go binaries and Docker image `tufin/oasdiff` | Apache-2.0 | **Integrate** as an optional subprocess; **borrow** its rule IDs and severities | https://github.com/oasdiff/oasdiff · https://github.com/oasdiff/oasdiff/releases/ · https://www.oasdiff.com/docs/breaking-changes |
| Optic | OpenAPI lint/diff/test. **Archived 12 Jan 2026** (Optic Labs → Atlassian) ⚠ | — | **Ignore** | https://www.oasdiff.com/docs/migrate-from-optic |
| OpenAPITools/openapi-diff | Java differ with HTML/MD/JSON/AsciiDoc reports and `--fail-on-incompatible` | Apache-2.0 ⚠ (not verified) | **Ignore** (needs a JVM) | https://github.com/OpenAPITools/openapi-diff |
| Bump.sh | Commercial docs and changelog hub. Builds a diff-based changelog per release and flags renames/deletes, type changes and new security requirements. Hubs give several APIs one changelog. Consumers subscribe by email (at most weekly) or RSS; teams get Slack and signed webhooks. Auto-changelog requires the Pro plan | Commercial | **Borrow UX** for the Changes page and subscriptions | https://docs.bump.sh/help/faq/ · https://bump.sh/pricing/ |
| Google AIP-180 / 181 / 185 / 158 | Defines source, wire and semantic compatibility. A rename counts as remove + add, and adding pagination is breaking | Public guidance | **Borrow** as the cited basis for our breaking/additive/docs severity rules | https://google.aip.dev/180 · https://google.aip.dev/181 · https://google.aip.dev/185 |
| Redocly CLI / Spectral | OpenAPI lint and bundle. Spectral has maintenance concerns ⚠ | Redocly maintained | **Borrow** Redocly later to lint docs-derived OpenAPI (IDEA-15/18) | https://cloudappi.net/en/vacuum-spectral-redocly-linter-apis-en/ |
| APIs.guru | Public OpenAPI directory, last refreshed around Apr 2023 ⚠ | — | **Ignore** | https://starlog.is/articles/automation/apis-guru-openapi-directory/ |

### C. Web change monitoring & notifications

| Tool | What it does | Licence | Verdict | URL |
|---|---|---|---|---|
| changedetection.io | Word/line/char diffs and Jinja2 notification templates (`diff`/`added`/`removed`). Notifies through Apprise and renders JS pages in a Playwright container. AI summaries are reportedly in the hosted tier ⚠ | Apache-2.0, plus `COMMERCIAL_LICENCE.md` for resale ⚠ | **Borrow** its templating and per-watch filters | https://github.com/dgtlmoon/changedetection.io |
| urlwatch | Chained filters (CSS/XPath/jq/html2text) and pluggable reporters (SMTP, Slack, Matrix, ntfy…) | MIT ⚠ (per an aggregator) | **Borrow** the filter-chain and reporter design | https://github.com/thp/urlwatch |
| Visualping | Commercial visual monitor | Commercial | **Ignore** | — |
| **Apprise** | One API to 100+ services: `workflows://WorkflowID/Signature/` (Teams via Power Automate), `slack://`, `mailto(s)://`, and desktop `windows://`/`macosx://`/`dbus://`. v2.0.1, 3 Oct 2026 (re-checked 2026-10-21 ✓) | BSD-2-Clause (re-checked 2026-10-21 ✓) | **Integrate** as the notifier backbone | https://pypi.org/project/apprise/ · https://appriseit.com/services/workflows/ |
| Microsoft Teams | Office 365 connectors were **switched off 18–22 May 2026**; only **Power Automate Workflows** webhooks work now (new URLs; old ones can't be revived). MessageCard is accepted, but its buttons don't render; interactivity needs Adaptive Cards. Posts appear under the default Workflows bot identity (re-checked 2026-10-21 ✓) | — | **Constraint**: the UI and docs must say "Workflows webhook URL" | https://devblogs.microsoft.com/microsoft365dev/retirement-of-office-365-connectors-within-microsoft-teams/ · https://mc.merill.net/message/MC1181996 |
| Standard Webhooks | Headers `webhook-id`, `webhook-timestamp`, `webhook-signature` (`v1` HMAC-SHA256, `v1a` Ed25519). Multiple signatures allow rotation; secrets use the `whsec_` prefix; replay tolerance is about 5 minutes | Open spec | **Integrate** for generic outbound webhooks | https://github.com/standard-webhooks/standard-webhooks/blob/main/spec/standard-webhooks.md |
| Feeds (Atom/RSS/JSON Feed) | Either feedgen or a ~40-line Jinja Atom template with no dependencies | feedgen BSD-2 / LGPLv3+ dual ⚠ | **Integrate** a filtered `/feeds/changes.atom` (prefer the template) | https://anaconda.org/conda-forge/feedgen |

### D. Docs for AI agents (llms.txt, MCP)

| Item | What it does | Licence | Verdict | URL |
|---|---|---|---|---|
| llms.txt | Spec page last modified 10 Aug 2026. Only the H1 is required; a blockquote summary, H2 link lists and `## Optional` are optional. Pages should offer `.md` alternates (`rel="alternate" type="text/markdown"`). `llms-full.txt` is a convention the spec page doesn't mention ⚠. Its value is contested, and Google reportedly doesn't consume it ⚠ | Open spec | **Integrate** (S); the value is for local agents and IDEs | https://llmstxt.org/ · https://www.mintlify.com/blog/the-value-of-llms-txt-hype-or-real |
| Microsoft Learn MCP | Hosted at `https://learn.microsoft.com/api/mcp`. Tools: `microsoft_docs_search`, `microsoft_docs_fetch`, `microsoft_code_sample_search`. `maxTokenBudget` caps output ⚠ | — | **Borrow** the tool surface (search, then fetch, with token budgets) | https://learn.microsoft.com/en-us/training/support/mcp-developer-reference · https://github.com/microsoftdocs/mcp |
| DeepWiki MCP | Tools `read_wiki_structure`, `read_wiki_contents`, `ask_question` at `https://mcp.deepwiki.com/mcp` | — | **Borrow** the tool shape (structure, then contents, then Q&A) | https://cognition.com/blog/deepwiki-mcp-server |
| Context7 | `resolve-library-id` then `get-library-docs` (renamed `query-docs` ⚠). **Already mirrors APS llms-full.txt** | — | **Ignore** (it is a consumer); tas-sync could feed it a fresher llms-full.txt | https://hub.docker.com/r/mcp/context7 · https://context7.com/llmstxt/aps_autodesk_llms-full_txt |
| docs-mcp-server (arabold) | Local docs indexer with MCP. Stores in SQLite with hybrid FTS plus optional vectors and supports many embedding providers. Sources: web, GitHub, npm, PyPI, folders, zip. Transports: stdio and streamable HTTP; web UI; version-targeted search. **No semantic diff or change history** | ⚠ not checked | **Borrow** its architecture. It is the closest OSS analogue; we position as APS-specialised and change-aware | https://github.com/arabold/docs-mcp-server |
| Obsidian Local REST API | REST plus MCP inside Obsidian (`https://127.0.0.1:27124/mcp/`, bearer key), with vault read/write/search/patch | ⚠ not checked | **Document interop**; don't duplicate it | https://github.com/coddingtonbear/obsidian-local-rest-api |
| MCP spec | **2025-11-25:** experimental Tasks, OIDC discovery, **403 for an invalid `Origin`** on Streamable HTTP. **2026-07-28** (RC locked 21 May; final 28 Jul 2026 per WorkOS/Google ⚠): stateless (no `initialize`, no `Mcp-Session-Id`); `Mcp-Method`/`Mcp-Name` headers required; MRTR replaces server→client requests; Tasks and MCP Apps became extensions; Roots, Sampling and Logging deprecated; `Last-Event-ID` resumability removed; `ttlMs`/`cacheScope` hints added | Open spec | **Constraint**: stateless, read-only tools with explicit handles; validate Origin | https://modelcontextprotocol.io/specification/2025-11-25/changelog · https://blog.modelcontextprotocol.io/posts/2026-07-28-release-candidate/ · https://workos.com/blog/mcp-stateless-spec-2026-07-28 · https://developers.googleblog.com/scaling-ai-agent-infrastructure-with-the-mcp-stateless-updates/ |
| MCP Python SDK v2 | `from mcp.server import MCPServer` replaces FastMCP. Transport options moved to `run()`; WebSocket transport and the experimental Tasks API were removed. One server serves both 2025-11-25 and 2026-07-28 clients (re-checked 2026-10-21 ✓). The SDK page does not itself call 2026-07-28 "final" (re-checked 2026-10-21 ✗; still ⚠) | ⚠ not checked | **Integrate**: mount `streamable_http_app()` at `/mcp` in FastAPI; `tas-sync mcp` for stdio | https://py.sdk.modelcontextprotocol.io/whats-new/ · https://py.sdk.modelcontextprotocol.io/migration/ |
| MCP Registry | Publish with `mcp-publisher` and a `server.json`; the namespace is verified by GitHub account or domain | — | **Integrate later** (S) | https://github.com/modelcontextprotocol/registry |

### E. Knowledge-base integration & publishing (output targets)

| Item | What it does | Licence | Verdict | URL |
|---|---|---|---|---|
| Obsidian **Bases** | Core plugin since 1.9.0 (early access 21 May 2025). A `.base` YAML file holds filters (and/or/not), formulas, and views (table, cards, list, map; Kanban reported in 1.14 ⚠). Can be embedded in a code block | Obsidian (proprietary app) | **Integrate**: replace the Dataview `_Dashboards` with zero-plugin `.base` files | https://obsidian.md/help/bases/syntax · https://obsidian.md/changelog/2025-05-21-desktop-v1.9.0/ |
| Dataview | Last release v0.5.70 (Apr 2025); successor Datacore in progress ⚠ | ⚠ not checked | **Deprioritise** (optional fallback only) | https://vaultpicks.net/obsidian-bases-vs-dataview/ |
| Obsidian Properties | Each key has one type across the whole vault (stored in `.obsidian/types.json` ⚠); mismatched values show a warning. `tags`, `aliases` and `cssclasses` are lists | — | **Integrate** type-stable frontmatter. Any `types.json` merge must be opt-in | https://obsidian.md/help/properties |
| Obsidian CLI | Official; GA in 1.12.4 (27 Feb 2026); 100+ commands; needs the desktop app running; young ⚠ | — | **Optional** helper, never a dependency | https://obsidian.md/changelog/2026-02-27-desktop-v1.12.4/ |
| Obsidian URI | `obsidian://open?vault=<name>&file=<path>` or `?path=<abs>`. On Windows, `path=` only works for vaults Obsidian already knows ⚠ | — | **Integrate** (S) "Open in Obsidian" links | https://obsidian.md/help/uri |
| Logseq | Split into OG (file-based, maintenance only) and DB (SQLite; beta 2.0.1 on 13 Jul 2026; read-only Markdown mirror) ⚠ | ⚠ not checked | **Ignore** as a sink for now | https://kompozy.io/news/logseq-2-0-db-version-beta |
| Quartz | Static site generator for Obsidian-flavoured Markdown (wikilinks, backlinks, graph). The v5 default lowercases and hyphenates URLs; v4 keeps casing ⚠ | ⚠ not checked | **Recipe / export target** | https://github.com/shommey/dockerized-quartz · https://community.obsidian.md/plugins/quartz-syncer |
| Starlight + starlight-obsidian | Astro docs theme with a plugin that publishes a vault (v0.10.x ⚠) | ⚠ not checked | **Recipe / export target** | https://github.com/HiDeoo/starlight-obsidian |
| MkDocs Material | In maintenance mode; successor is Zensical. EOL is 5 May 2027 per the changelog vs 5 Nov 2026 on the releases page ⚠. MkDocs core unmaintained since Aug 2024 ⚠ | ⚠ not checked | **Avoid**; consider Zensical later | https://squidfunk.github.io/mkdocs-material/blog/2025/11/05/zensical/ · https://squidfunk.github.io/mkdocs-material/changelog/ |
| Foam / Docusaurus | Not researched in depth | — | **Ignore** (the plain-Markdown sink covers them) | — |

### F. Local semantic search

| Item | What it does | Licence | Verdict | URL |
|---|---|---|---|---|
| FTS5 + vectors + RRF | Share a rowid between an FTS5 table and a vector table and merge with Σ 1/(k + rank), k≈60. A benchmark claims SQLite hybrid search is competitive up to ~100k docs ⚠ | — | **Integrate** | https://alexgarcia.xyz/blog/2024/sqlite-vec-hybrid-search/index.html · https://ceaksan.com/en/hybrid-search-fts5-vector-rrf · https://github.com/mycman/sqlite-vec-benchmark |
| sqlite-vec | 0.1.9 (31 Mar 2026) with a Windows x64 wheel; 0.1.10 alpha; **pre-v1, breaking changes expected** | ⚠ not checked | **Optional accelerator** behind an interface | https://pypi.org/project/sqlite-vec/ · https://github.com/asg017/sqlite-vec |
| fastembed | CPU embeddings. Default model BAAI/bge-small-en-v1.5 (MIT; quantised ONNX, ~67 MB, 384-d). **Some listed models are non-commercial** (Jina, CC-BY-NC) | Apache-2.0 | **Integrate** as a `[search]` extra with a model allowlist | https://pypi.org/project/fastembed/ · https://qdrant.github.io/fastembed/examples/Supported_Models/ |
| numpy brute force | Already a dependency. 30k chunks × 384 float32 ≈ 46 MB, so one matmul per query takes a few ms; no SQLite extension needed | BSD | **Baseline first** | — |
| LanceDB | Embedded vector DB that pulls in Arrow | ⚠ not checked | **Ignore** (overkill) | — |

### G. Distribution (local-first install)

| Option | What it does | Licence | Verdict | URL |
|---|---|---|---|---|
| `uv tool install` / `uvx` | The 2026 consensus default for Python CLIs: fast, and manages Python itself ⚠. pipx still works | — | **Integrate**: publish a wheel that includes the built web bundle | https://docs.bswen.com/blog/2026-03-05-uvx-vs-pipx/ · https://pydevtools.com/handbook/reference/pipx/ |
| PyApp | A few-MB Rust launcher. On first run it bootstraps python-build-standalone and installs the app via uv/pip | ⚠ not checked | **Integrate** for a Windows `.exe` | https://github.com/ofek/pyapp · https://ofek.dev/pyapp/latest/runtime/ |
| PyInstaller / Nuitka | Frozen binaries. Known problems: antivirus false positives, hidden imports, slow onefile startup ⚠ | — | **Avoid** unless a fully offline install is required | — |
| Tauri sidecar / pywebview | Native window around the local UI. Supervision, code signing and the updater are all DIY | — | **Defer**; only if non-developers need a tray app | https://github.com/matshoppenbrouwers/tauri-python-sidecar · https://github.com/orgs/tauri-apps/discussions/1645 · https://pywebview.flowrl.com/guide/freezing.html |
| Docker / compose | Already exists | — | **Keep** as the seam for team/server mode | — |

## APS-specific findings

1. **APS sanctions the CDN path.** `aps-docs-portal` SKILL.md documents our exact TOC and page URL patterns. It says "Never fetch `aps.autodesk.com/en/docs/...`" (a single-page app, consistent with our 406 note) and advises fetching each TOC and page once. It gives no rate-limit guidance.
2. **Stale slugs:** *"Old CDN repo slugs keep resolving but serve stale content."* A stored `cdn_source` must be re-resolved from the **current** TOC before each fetch, because a 200 from an old slug does not prove freshness. → Make this a pipeline invariant with a test.
3. **Titles drift in the routing table.** `forma_v1` is now "Forma Site Design API (Beta)" (ours: "Forma API (Beta)"); BuildingConnected uses "&" vs "and". → Refresh titles from the TOC root, record renames as events, and watch the table and `llms.txt` for **new source IDs** (IDEA-11).
4. **`aps-sdk-openapi`** covers 7 areas: authentication, construction, datamanagement, modelderivative, oss, secureserviceaccount, webhooks. Apache-2.0, 42 commits, no PRs to specs; mismatches go to issues (re-checked 2026-10-21 ✓). "Updated 16 Sep 2026" comes from the org listing; the repo page shows no date (re-checked 2026-10-21 ✗, unconfirmed ⚠). Coverage is partial, with "more to come". → The drift report (IDEA-12) serves users and APS.
5. **SDKs.**
   - Repos: `aps-sdk-net` (C#, 13 Jul 2026), `aps-sdk-java` (beta, 4 Jun 2026), `aps-sdk-node` (TS, 7 May 2026).
   - **NuGet (9):** SDKManager 1.1.2, Authentication 2.0.1, ModelDerivative 2.2.0, Oss 2.3.4 (13 Jul 2026), DataManagement 2.1.3, Webhooks 3.4.0, Construction.Issues 4.0.0-beta2, Construction.AccountAdmin 3.1.0-beta3, SecureServiceAccount 1.0.0-beta1.
   - **npm:** about 10 `@aps_sdk/*` packages.
   - **No official Python SDK.**

   → Track NuGet, npm and Maven via deps.dev, mapped to APIs (IDEA-6).
6. **llms.txt and Skills.**
   - The `llmstxt` repo (MIT, 26 commits) ships `llms.txt`, `llms-full.txt`, `llms-graphql.txt`, `llms-autolisp.txt`, `llms-kiro.txt` and `llms-sdk-net.txt`; the content reflects 2025 ⚠ (DeepWiki).
   - The APS Docs skill (8 Jun 2026) is now the recommended agent entry point. It installs from `aps.autodesk.com/llms.txt`; the skills repo is MIT, 56 commits, with a `.claude-plugin` marketplace config and evals.

   → Generate an always-current per-page `llms-full.txt` and a change-aware skill (IDEA-4).
7. **MCP at Autodesk.**
   - Autodesk servers: AutoCAD/Civil 3D (local, preview), Fusion Compute (remote, beta), Fusion Data (remote, GA), Fusion desktop (local, GA), Product Help (remote, GA; **not** APS developer docs), Revit (local, preview).
   - APS samples only: `aps-mcp-server-nodejs` (ACC via SSA) and `aps-mcp-app-example` (MCP Apps).
   - `@autodesk/dev-mcp` (`search_aps_docs`) has an **unverified publisher**; treat it as unofficial.
   - The Marketplace MCP publisher guide requires a tool manifest (its example uses 2025-11-25 over stdio), HTTPS-only calls, and **declaring every external domain and any AI/LLM provider plus the data sent, with consent**.

   → Apply these rules from day one (IDEA-2, IDEA-14).
8. **Announcements.** `https://aps.autodesk.com/rss.xml` is a live RSS 2.0 blog feed (latest item 21 Oct 2026). The Breaking Changes topic page is dynamic with no feed link. Monthly "News Recap" posts exist.
9. **Per-API dated changelogs** live in the docs tree. Examples: Automation, 2026-08-10, `approximateQueuePosition` added to `GET workitems/:id`; Data Management, 2025-08-04, APAC → AUS. → Parse them into entries for announced-vs-silent correlation (IDEA-9).

## Agnostic architecture sketches

Every adapter registers through `importlib.metadata` entry points (`tas_sync.sources`, `tas_sync.sinks`, …). This keeps the core single-process and local (D-local), while third-party or team-server adapters plug in later without forking.

### Sources (primary seam)

```python
class SourceAdapter(Protocol):
    kind: ClassVar[str]   # "aps_toc" | "openapi" | "html_site" | "git_markdown" | "feed" | "packages"
    def discover(self, spec: SourceSpec, scope: Scope) -> Discovery: ...        # entries + complete: bool + warnings
    def fetch(self, entry: Entry, cache: FetchCache) -> FetchResult: ...        # ok | not_modified | gone | failed (+ETag/Last-Modified/Retry-After)
    def parse(self, entry: Entry, raw: bytes, meta: FetchMeta) -> list[Document]: ...  # 1 fetch → N docs
    def identity(self, entry: Entry) -> str: ...                                 # stable doc_id, never a build slug
```

```text
Document { doc_id, source_id, kind ∈ {endpoint, guide, sdk_member, graphql_op, changelog_entry, announcement, package_release},
           title, breadcrumb[], canonical_url, body_md, links[], assets[],
           endpoint?: Operation{method, path_template, summary, description, params[{in,name,type,required,description}],
                                request_body?{content_type, schema}, responses{code→{description, schema}}, security{scopes[]}, deprecated},
           provenance{adapter, parser_version, fetched_at, raw_hash}, normalized_hash }
```

- `Operation` mirrors the OpenAPI Operation object. Endpoints from docs and from specs therefore share one diff engine, one severity model (aligned with oasdiff and AIP-180), one drift comparator and one OpenAPI exporter.
- `sources.yaml` gains an `adapter:` field that defaults to `aps_toc`, so existing files keep working.

| Adapter | discover | fetch | parse | Notes |
|---|---|---|---|---|
| `aps_toc` (today) | TOC JSON walk | CDN conditional GET | structured HTTP/SDK/GraphQL/prose parser | Re-resolve slugs every run (finding 2) |
| `openapi` (first new one) | URL list or git tree (`aps-sdk-openapi`) | raw.githubusercontent / contents API; `commits.atom` for change hints | one Document per operation | Optional oasdiff |
| `html_site` | `sitemap.xml` or same-prefix crawl; robots.txt | conditional GET; per-host rate limit | Trafilatura → MD | **Host allowlist (SSRF)**, max pages and depth |
| `git_markdown` | git tree | raw files or shallow clone | front matter + MD | SDK READMEs, samples |
| `feed` | RSS/Atom URL | conditional GET | items → `announcement` | APS `rss.xml`, GitHub `releases.atom` |
| `packages` | package list | deps.dev v3 / npm / NuGet flat-container | `package_release` | IDEA-6 |

### Outputs (primary seam)

```python
class Sink(Protocol):
    kind: ClassVar[str]
    capabilities: SinkCaps   # protected_regions, wikilinks, assets, incremental, deletes
    def plan(self, changes: ChangeSet, ctx: RenderCtx) -> SinkPlan: ...  # dry-run preview (like today's VaultPlan)
    def apply(self, plan: SinkPlan) -> SinkResult: ...                    # atomic per file; own manifest per sink
```

| Sink | Output |
|---|---|
| `obsidian_vault` (today's VaultWriter) | Notes, MOCs, protected regions, append-only `_Changes`, `.base` dashboards |
| `markdown_tree` | Plain MD with relative links; front matter compatible with Starlight, Zensical and Quartz (IDEA-17) |
| `jsonl` | One record per document version, plus change records, for pipelines and external RAG |
| `llms` | `llms.txt` (global and per API), per-API `llms-full.txt`, `llms-changes.txt` (IDEA-4) |
| `skill` | `SKILL.md` plus references for Claude Code, Copilot and Codex (IDEA-4) |
| `openapi` | Docs-derived OpenAPI 3.1 per API, tagged `x-tas-derived: true` (IDEA-15) |

One run can feed several sinks. Each sink owns its manifest, and no sink reads another sink's output.

### Notifiers (secondary)

- **Events:** `run.finished|failed`, `changes.breaking|digest`, `conflict.detected`, `source.unreachable`, `sdk.released`, `announcement.published`.
- **Envelope:** a CloudEvents-like JSON envelope whose `data` carries `run_id`, summary, counts, items, and links (dashboard, `obsidian://`, portal).
- **Rules:** `settings.yaml` `notifications:` holds `on`, `filter` (apis, severity, watchlist), named `channels`, `mode` (immediate, daily or weekly digest) and `quiet_hours`. A Settings tab offers "Send test". Channel secrets live in env or the keyring, never in YAML.
- **Channels:** Apprise (`workflows://`, `slack://`, `mailtos://`, `windows://`); a Standard-Webhooks-signed webhook with backoff and `webhook-id` dedupe; token-scoped pull feeds `/feeds/changes.atom|json?api=&severity=`; the in-app flyout.
- **Operations:** a delivery log, autoescaped Jinja2 templates (Markdown and plaintext), and coalescing within a time window.

### AI providers (secondary, off by default)

```python
class LLMProvider(Protocol):
    def complete(self, *, system: str, messages: list[Msg], max_tokens: int,
                 json_schema: dict | None = None) -> LLMResult: ...  # text, usage, model, cached
```

- **Implementations:** `httpx` only (already a dependency):
  - `openai_compatible`: OpenAI, Ollama `/v1`, LM Studio, vLLM, gateways, and Azure OpenAI's compatible endpoint ⚠ (verify).
  - `anthropic`: Messages API.
  - `any-llm` (Mozilla.ai; official SDKs, no proxy) is an acceptable optional backend.
  - **LiteLLM is excluded.**
- **Uses:** run summaries built from structured change items; breaking-change explanations with migration checklists; grounded Q&A that cites `page_id` and URL.
- **Guardrails:**
  - Admin enable switch plus a provider allowlist; hidden in offline mode.
  - Only public doc content is sent by default; user regions and notes need explicit opt-in.
  - Token budget and hard cost cap.
  - Cache keyed by (model, template version, input hash); versioned prompts.
  - Output labelled `ai_generated: true` and written outside protected regions.
  - Metadata-only audit log.
  - Marketplace-style declaration of providers and data sent.

### MCP server (agent access)

- **Transports:** stdio (`tas-sync mcp`) and Streamable HTTP via `MCPServer(...).streamable_http_app()` mounted at `/mcp`. The HTTP mount sits behind the existing token and Host/Origin middleware (an invalid Origin gets 403) and is the team-server seam.
- **Rules:** read-only and stateless, with explicit handles (`page_id`, `run_id`, cursors). Every tool takes `max_tokens`. Resource reads carry `ttlMs`/`cacheScope`. No elicitation or sampling.
- **Tools:**
  - `search_docs(query, api?, kind?, limit, max_tokens)` → hits with `page_id`, `portal_url`, `note_path`.
  - `get_page(page_id|url|note_path, section?, version?)`.
  - `get_endpoint(method, path)` → structured operation + docs/spec provenance.
  - `list_apis()`.
  - `list_changes(since?, api?, severity?, category?, cursor?)`.
  - `diff_page(page_id, from?, to?, mode=semantic|text)`.
  - `find_by_scope(scope)`.
  - `resolve_url(url)`.
  - `sdk_releases(package?, since?)`.
- **Resources and prompts:** resources `tas://page/{page_id}`, `tas://api/{source_id}/llms-full.txt`, `tas://changes/{run_id}`; prompts `breaking-changes-since`, `migrate-endpoint`.
- **Packaging:** `server.json` (MCP Registry); a Claude Code plugin/skill snippet in the style of the APS skills repo; a declared-domains manifest (`developer.doc.autodesk.com`, `developer.doc.config.autodesk.com`, `api.github.com`/`github.com`, package registries).

## Ranked ideas

The rank (= ID) is value to intent × fit ÷ effort. Effort: S ≤ 0.5 d · M 1–2 d · L 3–5 d · XL > 5 d. The URLs for each idea are in the Landscape and References sections.

| # | Name | What & why | Integration sketch | Effort | Risk | Group |
|---|---|---|---|---|---|---|
| IDEA-1 | Notification & subscription hub | People must learn what changed, and every peer pushes changes out. Covers breaking/additive changes, failed runs, SDK releases and announcements, filtered by API, severity and watchlist; immediate or digest | `notify/`, Apprise, Standard Webhooks signer, Atom/JSON feeds, Settings tab + test-send, post-run hook, delivery log | M | Low. Teams needs Workflows URLs | Must-have |
| IDEA-2 | Change-aware APS docs MCP server | No official one exists, and the APS skill has no history, diffs or offline search. Answers "what changed since my last release?" in the IDE. D-AI with no LLM | SDK v2 `MCPServer`, stdio + `/mcp`, stateless read-only tools, token budgets, Origin check, `server.json` | M | Spec churn (SDK v2 dual-revision mitigates); HTTP-mode auth | Differentiator |
| IDEA-3 | One-command install & guided first run | `uv tool install tas-sync` (wheel includes the UI) → `tas-sync init` (vault, APIs, schedule, notifications) → `serve --open`. PyApp `.exe` on Windows; compose for teams | CI bundles web assets; `init` wizard; `doctor` checks CDN, proxy and certs | M | Asset packaging; corporate SSL interception | Must-have |
| IDEA-4 | Agent context exports | `llms.txt` (global and per API), per-API `llms-full.txt`, `llms-changes.txt` and a SKILL.md bundle routing to local files or MCP. Unlike APS's 2025-state files, these are always current. Served at `/llms.txt` and written to `_Exports/` | `llms` + `skill` sinks | S | Crawler value is contested; the value is local agents | Differentiator |
| IDEA-5 | Supply-chain & licence guardrails | Hash-locked deps, `pip-audit`/`npm audit`, Dependabot, licence allowlist. Ban LiteLLM, in-process AGPL and CC-BY-NC models. Heavy deps go behind extras | CI job + `docs/dependencies.md`; extras `[graph]`, `[search]`, `[llm]`, `[notify]` | S | None; prevents real 2026 incidents | Must-have |
| IDEA-6 | SDK & package tracking v2 | Track `aps-sdk-*` releases via `releases.atom`/`tags.atom` (no token, avoids 60 req/h) with REST fallback. Track NuGet, npm and Maven via deps.dev v3, mapped to APIs | `packages` + `feed` adapters; `APS/_SDKs/{package}.md`; `sdk.released` | M | Atom feeds are undocumented | Must-have |
| IDEA-7 | Hybrid local search | FTS5 BM25 plus local fastembed vectors via RRF; heading-based chunks with filters. Feeds UI search, Quick Open, MCP `search_docs` and Q&A | `search/`; BLOB embeddings; numpy baseline; optional sqlite-vec; `[search]` extra; offline model path | M | 67 MB model on locked networks; sqlite-vec pre-v1 | Must-have |
| IDEA-8 | OpenAPI source + oasdiff-grade rules | Ingest `aps-sdk-openapi` as a source. Use oasdiff `breaking`/`changelog` JSON if the binary is present, otherwise the built-in engine. Align severities with oasdiff rule IDs and AIP-180. **Proves the source seam** | `openapi` adapter; `diff/openapi.py`; rule map; "spec available" badge | L | Only 7 areas; optional binary | Differentiator |
| IDEA-9 | Changelog & announcement correlation | Parse Change History pages into entries and ingest APS RSS; link them to diffs. Flag **silent** breaking diffs (no entry within ±N days) and **announced-not-visible** items | `changelog_entry` + `announcement` docs; correlation job; "announced"/"silent" badges | M | Formats vary; heuristic matching | Must-have |
| IDEA-10 | Obsidian-native outputs | `.base` dashboards (Coverage, Recent, Breaking, By scope) with no plugins. One type per property key. Opt-in `types.json` merge. `obsidian://` links. CLI/Local REST API interop documented | `vault-templates/*.base`; frontmatter type map + vault-wide type test | S–M | `types.json` is user config; Bases is still evolving | Must-have |
| IDEA-11 | Smart polling + new-API discovery | Hourly conditional GETs of the 26 TOCs plus the feeds. A structural (slug-insensitive) TOC change queues a subtree sync; the full sync stays weekly. Diff the official routing table and `llms.txt` for new IDs and renames | `probe` job; per-source cadence, jitter, Retry-After; "New API" alert | M | Slugs change on redeploy, so compare structure | Must-have |
| IDEA-12 | Docs-vs-spec drift report | Compare shared endpoints: missing ones, param name/required/type, response codes, scopes. Drift page plus issue-ready Markdown (APS asks for issues) | Comparator over normalised `Operation`s (`:id` ↔ `{id}`) | M (after IDEA-8) | Normalisation false positives | Differentiator |
| IDEA-13 | "What breaks for me" impact | Watchlists (endpoints, scopes, packages) plus an optional **local, read-only** repo scan (`*.csproj`, `package.json`, `pom.xml`, APS paths). Personal report and alerts; the graph shows endpoint → scope → package | `impact/`; watchlist UI; notifier `watchlist:` filter | L | Scan false positives; the scan stays local | Differentiator |
| IDEA-14 | Optional provider-agnostic LLM layer | Run summaries, breaking-change explanations with migration checklists, cited Q&A. Off by default; any OpenAI-compatible or Anthropic endpoint, including Ollama (D-AI) | httpx clients, budgets, cache, labels, audit | M | Org data/provider policy; cost; hallucination (mitigated by structured input + citations) | Differentiator |
| IDEA-15 | Docs-derived OpenAPI 3.1 export | Best-effort spec per API (`x-tas-derived: true`). Enables Postman import, oasdiff over **all 26** APIs, Redocly lint, codegen trials | `openapi` sink | L | Lossy types; could be mistaken for official | Differentiator |
| IDEA-16 | Vault git history | Optional commit per run, digest as message, `tas-sync` as author. Blame, time travel and revert in Obsidian Git (v2 roadmap D4, internal) | `vault/git.py` via `git` CLI; skip if the user manages the repo | S–M | Clashes with the user's Obsidian Git (detect and skip) | Nice-to-have |
| IDEA-17 | Static publishing recipes | Read-only team portal from the `markdown_tree` sink: Quartz v5 and Starlight + starlight-obsidian; no MkDocs core. Cheapest team-sharing seam under D-local | Docs + `tas-sync export site --flavor quartz\|starlight` | M | Quartz v5 link casing | Nice-to-have |
| IDEA-18 | Docs health lint & feedback | Per-API score: missing descriptions, empty sections, broken links, scope-name drift, no samples, Redocly lint. Feedback export (`llmstxt-feedback@autodesk.com`, GitHub issues) | `quality/` checks after parse; "Docs health" dashboard | M | Noise (needs thresholds) | Nice-to-have |
| IDEA-19 | MCP App interactive diff | Diff view served as an MCP Apps extension UI (sandboxed iframe) so chat clients render it inline; APS has an example | On IDEA-2; reduced diff bundle | M | Extension maturity and client support | Nice-to-have |
| IDEA-20 | Generic source adapters | `html_site` (sitemap/crawl + Trafilatura, robots.txt, host allowlist), `git_markdown`, `feed`; crawl4ai extra for JS sites. Full D-agnostic, but the seam itself comes from IDEA-8 | Source adapter sketch | L–XL | Scope creep (v2 D6 "out of scope"); SSRF | Nice-to-have |

**Mapping to the decisions:**
- **D-agnostic:** sources go IDEA-8 → IDEA-6/IDEA-9 → IDEA-20; outputs go IDEA-10 → IDEA-4 → IDEA-15/IDEA-17.
- **D-AI:** IDEA-2 (no LLM) comes before IDEA-14 (opt-in LLM).
- **D-local:** IDEA-3, IDEA-7 and IDEA-17; the `/mcp` mount and token-scoped feeds are the team-server seams.

## Supply-chain & licence guardrails

Technical facts only. **Licence suitability must be confirmed with internal owners (Legal / OSS review); nothing here is a licence determination.**

- **LiteLLM.**
  - **21 Oct 2026:** a hijacked release pipeline published `litellm==1.107.0` to PyPI (11:39–13:23 UTC) and to Docker Hub/GHCR (`latest`, `main-latest`, `main-stable`). The payload was malware that steals credentials and loads remote-code tools; indicators are `cook.pth` and `sitecustomize.py`, which run on any Python start. The vendor says prior versions are safe (pin ≤ 1.106.2), and the investigation is ongoing (re-checked 2026-10-21 ✓).
  - **24 Mar 2026:** v1.82.7/1.82.8 were compromised (not re-checked).
  - → Exclude LiteLLM, and avoid packages that run code at interpreter start (`.pth`).
- **Hygiene.** Hash-locked deps (`uv lock` / `--generate-hashes`), `pip-audit` + `npm audit` in CI, Dependabot. Use stdlib/`httpx` for thin integrations; heavy deps go behind extras.
- **Licence facts for review:**
  - Firecrawl core is AGPL-3.0 (SDKs MIT).
  - ReaderLM-v2 is CC-BY-NC-4.0.
  - Some fastembed-listed models (Jina) are CC-BY-NC; the default bge-small-en-v1.5 is MIT.
  - crawl4ai is Apache-2.0 with an attribution request.
  - Trafilatura is Apache-2.0 only from 1.8.0 (GPLv3+ before).
  - changedetection.io has a commercial-resale clause ⚠.
  - feedgen is BSD-2 vs dual BSD/LGPLv3+ ⚠.
  - Apprise is BSD-2-Clause (re-checked ✓); oasdiff is Apache-2.0; `aps-sdk-openapi` is Apache-2.0 (re-checked ✓); APS `llmstxt`/`skills` are MIT.
- **MCP churn.** 2026-07-28 removed sessions; SDK v2 dropped experimental Tasks and WebSocket (re-checked ✓). Keep tools stateless and avoid elicitation and sampling.
- **Disclosure and safety.** Declare every external domain and any AI provider plus the data sent; HTTPS only; user consent. Generic `html_site` needs a host allowlist and page/depth caps (SSRF).
- **Operational:**
  - Teams accepts Workflows URLs only (re-checked ✓).
  - GitHub atom feeds are undocumented, so keep the REST + token fallback.
  - Always re-resolve APS slugs from the current TOC.
  - MkDocs is in transition (Zensical 0.1 around 5 Nov 2026 ⚠).
  - llms.txt value is contested, so don't over-invest.

## References

APS
- https://github.com/autodesk-platform-services/aps-sdk-openapi · https://aps.autodesk.com/blog/openapi-specs-are-here
- https://github.com/orgs/autodesk-platform-services/repositories?q=aps-sdk&type=all · https://github.com/autodesk-platform-services/aps-sdk-net
- https://www.nuget.org/profiles/AutodeskPlatformServices.SDK · https://www.npmjs.com/~aps.sdk · https://aps.autodesk.com/blog/migrating-new-aps-nodejs-sdk-0 · https://aps.autodesk.com/blog/migrating-new-aps-net-sdk
- https://github.com/autodesk-platform-services/llmstxt · https://aps.autodesk.com/blog/unlock-ai-driven-development-aps-llmstxt · https://context7.com/llmstxt/aps_autodesk_llms-full_txt
- https://aps.autodesk.com/blog/your-agent-just-learned-code-aps · https://github.com/autodesk-platform-services/skills · https://raw.githubusercontent.com/autodesk-platform-services/skills/main/skills/aps-docs-portal/SKILL.md
- https://help.autodesk.com/view/ADSKMCP/ENU/ · https://aps.autodesk.com/marketplace/mcp-publisher-guide · https://github.com/autodesk-platform-services/aps-mcp-server-nodejs · https://github.com/autodesk-platform-services/aps-mcp-app-example · https://aps.autodesk.com/blog/building-custom-mcp-servers-autodesk-platform-services · https://aps.autodesk.com/blog/authentication-patterns-aps-mcp-servers · https://github.com/Guidogl/autodesk-mcp (unverified third-party)
- https://aps.autodesk.com/rss.xml · https://aps.autodesk.com/topics/breaking-changes · https://aps.autodesk.com/en/docs/design-automation/v3/change_history/changelog_v3 · https://aps.autodesk.com/en/docs/data/v2/change_history/changelog_v2/

MCP and agent docs
- https://modelcontextprotocol.io/specification/2025-11-25/changelog · https://blog.modelcontextprotocol.io/posts/2026-07-28-release-candidate/ · https://workos.com/blog/mcp-stateless-spec-2026-07-28 · https://developers.googleblog.com/scaling-ai-agent-infrastructure-with-the-mcp-stateless-updates/
- https://py.sdk.modelcontextprotocol.io/whats-new/ · https://py.sdk.modelcontextprotocol.io/migration/ · https://github.com/modelcontextprotocol/registry
- https://github.com/arabold/docs-mcp-server · https://learn.microsoft.com/en-us/training/support/mcp-developer-reference · https://github.com/microsoftdocs/mcp · https://cognition.com/blog/deepwiki-mcp-server · https://hub.docker.com/r/mcp/context7
- https://llmstxt.org/ · https://www.mintlify.com/blog/the-value-of-llms-txt-hype-or-real · https://github.com/coddingtonbear/obsidian-local-rest-api

Extraction
- https://github.com/unclecode/crawl4AI · https://pypi.org/project/Crawl4AI/ · https://github.com/firecrawl/firecrawl · https://trafilatura.readthedocs.io/ · https://pypi.org/project/trafilatura/ · https://github.com/jina-ai/reader · https://jina.ai/models/ReaderLM-v2/ · https://thunderbit.com/blog/markitdown-review · https://www.glukhov.org/documentation-tools/markdown/convert-html-to-markdown-in-python/ · https://github.com/BuilderIO/gpt-crawler

API diffing
- https://github.com/oasdiff/oasdiff · https://github.com/oasdiff/oasdiff/releases/ · https://www.oasdiff.com/docs/breaking-changes · https://www.oasdiff.com/docs/migrate-from-optic · https://github.com/OpenAPITools/openapi-diff · https://docs.bump.sh/help/faq/ · https://bump.sh/pricing/ · https://google.aip.dev/180 · https://google.aip.dev/181 · https://google.aip.dev/185 · https://cloudappi.net/en/vacuum-spectral-redocly-linter-apis-en/ · https://starlog.is/articles/automation/apis-guru-openapi-directory/ · https://spec.openapis.org/oas/v3.2.0.html

Monitoring and notifications
- https://github.com/dgtlmoon/changedetection.io · https://github.com/thp/urlwatch · https://pypi.org/project/apprise/ · https://appriseit.com/services/workflows/ · https://devblogs.microsoft.com/microsoft365dev/retirement-of-office-365-connectors-within-microsoft-teams/ · https://mc.merill.net/message/MC1181996 · https://github.com/standard-webhooks/standard-webhooks/blob/main/spec/standard-webhooks.md · https://anaconda.org/conda-forge/feedgen

Knowledge base and publishing
- https://obsidian.md/help/bases/syntax · https://obsidian.md/changelog/2025-05-21-desktop-v1.9.0/ · https://vaultpicks.net/obsidian-bases-vs-dataview/ · https://obsidian.md/help/properties · https://obsidian.md/changelog/2026-02-27-desktop-v1.12.4/ · https://obsidian.md/help/uri · https://kompozy.io/news/logseq-2-0-db-version-beta · https://community.obsidian.md/plugins/quartz-syncer · https://github.com/shommey/dockerized-quartz · https://github.com/HiDeoo/starlight-obsidian · https://squidfunk.github.io/mkdocs-material/blog/2025/11/05/zensical/ · https://squidfunk.github.io/mkdocs-material/changelog/

Search
- https://alexgarcia.xyz/blog/2024/sqlite-vec-hybrid-search/index.html · https://pypi.org/project/sqlite-vec/ · https://github.com/asg017/sqlite-vec · https://pypi.org/project/fastembed/ · https://qdrant.github.io/fastembed/examples/Supported_Models/ · https://ceaksan.com/en/hybrid-search-fts5-vector-rrf · https://github.com/mycman/sqlite-vec-benchmark

Distribution
- https://docs.bswen.com/blog/2026-03-05-uvx-vs-pipx/ · https://pydevtools.com/handbook/reference/pipx/ · https://github.com/ofek/pyapp · https://ofek.dev/pyapp/latest/runtime/ · https://github.com/matshoppenbrouwers/tauri-python-sidecar · https://github.com/orgs/tauri-apps/discussions/1645 · https://pywebview.flowrl.com/guide/freezing.html

Supply chain and LLM adapters
- https://docs.litellm.ai/blog/security-incident-oct-21-2026 · https://docs.litellm.ai/blog/security-update-march-2026 · https://securitylabs.datadoghq.com/articles/litellm-compromised-pypi-docker/ · https://github.com/mozilla-ai/any-llm · https://blog.mozilla.ai/introducing-any-llm-a-unified-api-to-access-any-llm-provider/

Package tracking
- https://docs.deps.dev/api/v3/ · https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api · https://github.com/github/docs/issues/38439
