# 37. Postman collection builder (A9)

Status: **built locally on 2026-10-31, not yet proven in CI.** Section 10 lists where the build differs from this plan. Owner decisions taken 2026-10-31:

| Question | Decision |
|---|---|
| Where users pick endpoints | A dedicated builder page (wizard), searching across all sources |
| What the download contains | A `.zip` with `<name>.postman_collection.json` and `<name>.postman_environment.json`; each file can also be downloaded on its own |
| Persistence | Named collection definitions are saved and can be exported again; the app shows which endpoints changed since the last export |
| Authentication | Derived from each endpoint's documented auth context and scopes; the user can override |

## 1. Goal

A user picks HTTP endpoints from any synced source (APS pages and OpenAPI operations), names the collection, adjusts variables and auth, previews the result and downloads files that import into Postman and run with no hand edits other than filling in credentials and IDs.

Non-goals for A9: importing Postman files, syncing to the Postman cloud API, writing chained test scripts between requests (for example "set `project_id` from the response"), GraphQL and SDK pages, an MCP tool for building collections.

## 2. Reference: what the APS collections do

Taken from the `autodesk-platform-services` GitHub repos (`aps-postman-collections`, `aps-tutorial-postman`, the per-API `aps-*-postman.collection` repos) and the APS blog post "Using 3-legged OAuth v2 with Postman".

**Copy:**

- Collection format v2.1.0, one host variable (`{{base_domain}}` there; `{{base_url}}` here).
- 3-legged: collection-level Postman `oauth2` auth with the v2 authorize and token URLs, `{{client_id}}` and `{{client_secret}}`, the scopes, a callback URL, and "send client credentials as Basic auth header".
- 2-legged: a pre-request script that caches a token with an expiry time and only fetches a new one when it has expired.
- Path parameters as `:param` with `url.variable` bound to `{{env_var}}`.
- Optional query parameters and headers included but disabled, each with a description.
- A docs link in every request description.
- `noauth` on requests that need no security.
- Ship both a collection and an environment file.

**Avoid (bugs found in the reference repos):**

- The retired `/authentication/v1/authenticate` endpoint. Use `/authentication/v2/token` with a Basic header.
- Mixed token variable names (`ACCESS_TOKEN`, `2_LEGGED_TOKEN`, `3LeggedToken`) that leave requests silently without a token. Every `{{var}}` we emit must be defined, and the tests check it.
- Hard-coded live tokens and signed URLs in exported files. We never emit secret values.
- Malformed hosts (`{{base_domain}}construction`, no slash) and `}}}}` headers. The tests check URL shape.
- The legacy `postman.setEnvironmentVariable` and `responseBody` APIs. Use `pm.*` only.
- Hard-coded regions. Use a `{{region}}` variable when an endpoint takes `x-ads-region` or `region`.

## 3. Data we already have, and the gaps

Endpoints live in `documents.model_json` as `PageDocument.endpoint` (`HttpEndpoint`, `source/apiripple/parse/models.py:62`). They are read with `Database.current_document()` and `list_current_documents()` (`store/db.py:1685`, `:1706`) and keyed by `page_id`.

A real APS page (`acc_v1`, POST assets:batch-create V2) has:

- `resource_url = https://developer.api.autodesk.com/construction/assets/v2/projects/{projectId}/assets:batch-create`
- `auth_context = "user context required"`
- `scopes = [data:write, data:create]`
- headers with a required flag
- path parameters in `uri_parameters`
- flattened `body_parameters`
- a curl request sample and a JSON response sample in `code_samples`

Auth context values in the local store, compared case-insensitively:

| Value | Count |
|---|---|
| user context required | 812 |
| user context optional | 202 |
| app only | 99 |
| (blank) | 35 |
| no security required | 10 |

| Gap | Effect | Fix in A9.0 |
|---|---|---|
| OpenAPI `resource_url` is the path only; servers are dropped (`parse/openapi.py`) | No base URL for OpenAPI requests | Keep `servers[*].url` on the endpoint as `server_urls: list[str]` |
| `Parameter` has no location; OpenAPI query parameters are only marked by a "(query)" prefix on the description, and APS pages put path and query parameters together in `uri_parameters` | We cannot tell path from query parameters | Add `Parameter.location: "" \| "path" \| "query" \| "header" \| "cookie"`, filled by the OpenAPI parser. For APS pages and older documents, the generator infers it: a name inside `{...}` in `resource_url` means path, otherwise query |
| OpenAPI request body examples are discarded | Body skeletons only | Keep the first media-type `example` (or the first of `examples`) as `HttpEndpoint.request_example: str` |

**Hash safety (must hold).** `parse/openapi.py:323` hashes the whole model dump, so a new field changes every operation's `content_hash` and the next sync would write a change row for every operation. `normalize.py` does the same for the normalized hash. The new fields are always left out of both (`ENRICHMENT_KEYS`, `strip_enrichment`), and a test pins the hashes recorded on `main`. `html_parser.py` hashes its own digest and is not affected. The APS HTML parser gets no new fields in A9.

## 4. Generator design

New package `source/apiripple/postman/`, built from pure functions with no I/O, so it is easy to test and golden-file:

| File | Responsibility |
|---|---|
| `models.py` | `CollectionSpec` (pydantic): name, description, folder strategy, auth override, variable overrides, ordered items (`page_id`, optional folder and name override) |
| `auth.py` | Normalise the auth context; work out the collection and request auth blocks and the scope unions |
| `request.py` | One `PageDocument` to one Postman item (URL, parameters, headers, body, description, examples) |
| `variables.py` | Collect, deduplicate and name variables; check that every `{{var}}` is defined |
| `builder.py` | `build(spec, docs) -> BuildResult(collection, environment, warnings)` |
| `export.py` | Serialise with `sort_keys`, stable IDs, and zip packaging |

### 4.1 URL

- Split `resource_url` into origin and path.
- The most common origin across the selection becomes `{{base_url}}`, defaulting to `https://developer.api.autodesk.com`. Any other origin gets its own variable named from the host (`{{base_url_<host_slug>}}`).
- OpenAPI operations use `server_urls[0]`. With no server, they use `{{base_url}}` and a warning.
- Build `url.raw`, `host` and `path` together and check them: the raw URL equals host + `/` + path.
- Path templates become `:name`, with `url.variable[{key, value: "{{name}}", description}]`.
- Query parameters go in `url.query`. Optional ones are disabled. Each gets a description and a blank value.
- A regional path segment such as `/da/us-east/v3` is left as documented, and the request description notes it.

### 4.2 Headers

- Drop `Authorization`; the auth block handles it.
- Set `Content-Type` from `data_format` (JSON to `application/json`, form to `application/x-www-form-urlencoded`) or from the OpenAPI media type.
- Required headers are enabled, optional ones disabled; each has a description.
- `x-ads-region` gets `{{region}}`. `x-user-id` is always disabled, with the documented description.

### 4.3 Body

Bodies are built in this order:

1. OpenAPI `request_example`.
2. The `-d`/`--data`/`--data-raw` payload of a curl `code_samples` entry, parsed with `shlex`. Only the data argument is read, so a bearer token in the sample's headers is never copied. If the payload is not valid JSON (samples often hold `...`), the skeleton is used when the page lists fields; with no fields it is kept as raw text with a warning.
3. A skeleton built from `body_parameters` (nested through `parent_path`), with typed placeholders: `""`, `0`, `false`, `[]`, `{}`.

The mode is `raw` with `options.raw.language: "json"`, `urlencoded` for form endpoints, or `file` for octet-stream uploads.

### 4.4 Name, description, examples

- Name: the page `display_name` (for example `POST assets:batch-create V2`), made unique within its folder.
- Description (Markdown): the endpoint description, auth context, scopes and `[Documentation](portal_url)`.
- Saved example (`response[]`): a JSON `code_samples` entry that is not a curl command, under the first documented 2xx status code. It is used only when it parses as JSON.

### 4.5 Folders

| Strategy | Layout |
|---|---|
| `by_api_resource` (default) | API title, then the resource group: the breadcrumb without "API Reference", "HTTP Specification" and the page itself |
| `by_api` | API title only |
| `flat` | No folders |

Order within each folder follows the order in the basket.

### 4.6 Authentication

Normalised contexts:

| Context | Matches |
|---|---|
| `app` | "app only" |
| `user` | "user context required" |
| `either` | "user context optional" |
| `none` | "no security required" |
| `unknown` | blank, which is treated as `either` and raises a warning |

| Selection | Collection auth | Per request |
|---|---|---|
| All `user` | `oauth2`: authorization code, `{{auth_base_url}}/authentication/v2/authorize` and `/token`, `{{client_id}}`, `{{client_secret}}`, scope = `{{scopes_3lo}}`, `redirect_uri` = `{{callback_url}}`, client authentication by header, token name `aps-3lo` | Inherit |
| All `app` or `either` | `bearer {{access_token}}` plus the 2-legged pre-request script | Inherit |
| Mixed | `bearer {{access_token}}` plus the 2-legged script | `user` requests get the `oauth2` block; `none` requests get `noauth`. Preview warns that two token types are in use |
| Override (`2lo`, `3lo`, `bearer_only`) | As chosen | `none` keeps `noauth` |

Scopes: `scopes_2lo` is the sorted union of the scopes on `app` and `either` endpoints, and `scopes_3lo` is the union on `user` endpoints. Both are environment variables the user can edit.

2-legged pre-request script (collection level; `pm.*` only; skips when the request has its own auth):

```js
if (pm.request.auth && pm.request.auth.type !== "bearer") return;
const token = pm.environment.get("access_token");
const expires = Number(pm.environment.get("token_expires_at") || 0);
if (token && Date.now() < expires - 60000) return;
pm.sendRequest({
  url: pm.environment.get("auth_base_url") + "/authentication/v2/token",
  method: "POST",
  header: {
    "Content-Type": "application/x-www-form-urlencoded",
    Authorization: "Basic " + btoa(pm.environment.get("client_id") + ":" + pm.environment.get("client_secret")),
  },
  body: { mode: "urlencoded", urlencoded: [
    { key: "grant_type", value: "client_credentials" },
    { key: "scope", value: pm.environment.get("scopes_2lo") },
  ] },
}, (err, res) => {
  if (err || res.code !== 200) { console.error("APS token request failed", err || res.text()); return; }
  const body = res.json();
  pm.environment.set("access_token", body.access_token);
  pm.environment.set("token_expires_at", String(Date.now() + body.expires_in * 1000));
});
```

### 4.7 Variables

- **Environment (`_postman_variable_scope: "environment"`):** `base_url` (and any extra hosts), `auth_base_url`, `client_id`, `client_secret` (type `secret`), `callback_url` (default `https://oauth.pstmn.io/v1/callback`), `scopes_2lo` and `scopes_3lo` (only the ones in use), `access_token` (secret), `token_expires_at`, `region` (default `US`, only if used). Then one entry per distinct path parameter name, with an empty value and the first non-empty parameter description.
- **Names:** kept as documented (`projectId`, `hub_id`) so they match the docs. Names that differ only by case are merged and the preview warns about it.
- **Overrides:** the user can set initial values, mark variables secret, rename them (every reference is rewritten) and add custom variables.
- **Secrets are never stored or exported with a value.** The API rejects a value for any variable marked secret, plus `client_secret` and `access_token`, which are always secret.
- **Check:** after building, every `{{name}}` in the collection (URLs, headers, bodies, auth, scripts through `pm.environment.get("…")`) must be defined in the environment or in the collection `variable` block. If one is not, it is a build error, not a warning.
- The collection `description` explains the setup: pick the environment, fill in `client_id` and `client_secret`, register `callback_url` on the APS app, and fill in the IDs.

### 4.8 Stable output

- `info._postman_id` = `uuid5(NAMESPACE, collection_id)`; each item `id` = `uuid5(collection_id, page_id)`. Re-importing therefore updates the collection in Postman instead of adding a duplicate.
- The same spec and the same documents give byte-identical JSON.
- File names: the name turned into a slug, plus `.postman_collection.json` or `.postman_environment.json`; the zip is `<slug>.postman.zip`.

## 5. Storage

Migration `009_postman_collections.sql`:

```sql
CREATE TABLE postman_collections (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE,
  description TEXT NOT NULL DEFAULT '',
  settings_json TEXT NOT NULL DEFAULT '{}',   -- folder strategy, auth override, variable overrides (no secret values)
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  last_exported_at TEXT
);
CREATE TABLE postman_collection_items (
  collection_id INTEGER NOT NULL REFERENCES postman_collections(id) ON DELETE CASCADE,
  page_id TEXT NOT NULL,
  position INTEGER NOT NULL,
  folder_override TEXT,
  name_override TEXT,
  exported_content_hash TEXT,                 -- set on each export
  PRIMARY KEY (collection_id, page_id)
);
```

Change awareness: an item is **changed** when its current `content_hash` differs from `exported_content_hash`, and **missing** when the page has no current document (it was removed, or its source was deleted). A missing item is left out of the export with a warning, never dropped silently. The backup and restore and the workspace migration code must include the new tables; check `apiripple backup`.

## 6. HTTP API

New router `web/routers/postman_router.py`, mirrored under `/api/v1` by `api_v1.py`. The TypeScript types are regenerated with `npm run generate:api`.

| Method and path | Purpose |
|---|---|
| `GET /api/postman/endpoints?q=&source_id=&method=&auth=&limit=&offset=` | Endpoint catalogue across sources (`http_reference` only): `page_id`, source, API title, method, path, title, auth context, scopes |
| `GET /api/postman/collections` | List with item count, last export, changed and missing counts |
| `POST /api/postman/collections` | Create from a `CollectionSpec`; 409 on a duplicate name |
| `GET`, `PUT`, `DELETE /api/postman/collections/{id}` | Read, replace, delete |
| `POST /api/postman/preview` | Body `{spec, collection_id?}`. Builds an unsaved draft: returns collection, environment, warnings, missing page ids and a summary (folders, requests, auth mode, scopes, variables). `collection_id` keeps the saved collection's ids |
| `GET /api/postman/collections/{id}/export?part=zip\|collection\|environment` | Download with `Content-Disposition: attachment`; records `last_exported_at` and the hash of each item. A build error returns 422 with the problem list |

Builds run inline: a selection of a few hundred endpoints is built from in-memory JSON in milliseconds, so no job is needed. Limit: 1,000 items per collection; above that, the API returns 422.

## 7. UI

Nav: a new item "Postman collections" in the Library group (`web/src/layout/navConfig.tsx`). Code goes in `web/src/features/postman/`.

- **`/postman` (list):** a DataGrid with name, endpoints, last exported, and changed and missing counts shown as text plus an icon, never colour alone. Actions: "New collection", download, duplicate, delete with confirmation. All four list states are covered (loading, empty, error, populated).
- **`/postman/new` and `/postman/:id` (builder):** a three-step wizard following the UX4-6 pattern. The step and the filters live in the URL, as the v3 UX spec §6 requires.
  1. **Endpoints.** A catalogue table with filters for search, source, method and auth, row checkboxes, select all on the current page, and keyboard operation. Beside it, a basket grouped by the folder strategy, with remove, move up and move down, and changed or missing badges.
  2. **Settings.**
     - Name and description.
     - Folder strategy.
     - Auth: shows the derived mode and scopes, with an override.
     - Variables: a table with name, initial value, secret, description and "used by N requests"; supports rename and adding a custom variable.
     - Secret inputs never send a value; a hint explains that values go into Postman.
  3. **Review and download.** Summary, warnings and errors inline, and a folder and request tree. A collapsed read-only JSON view of both files, then save, "Download .zip", and links for each file.
- Copy uses sentence case. Dialogs use weave Dialog only. WCAG 2.2 AA with no serious axe issues. The feature is lazy-loaded so it stays inside the bundle budget.

## 8. Tests

**pytest, `tests/test_a9_postman.py`:**

- Hash safety: an unchanged OpenAPI fixture gives the same `content_hash` as before A9.0. The new fields are filled in (`location`, `server_urls`, `request_example`).
- URL: a path template becomes `:var` plus `url.variable`; APS path and query parameters are inferred; extra hosts get their own variables; `raw` matches `host` and `path`.
- Headers: `Authorization` is dropped, `Content-Type` is derived, and `x-ads-region` and `x-user-id` are handled.
- Body: the order (OpenAPI example, then curl, then skeleton); a nested skeleton; a curl bearer token is never copied; invalid JSON falls back with a warning.
- Auth: one test per context; the mixed case; each override; scope unions.
- Variables: deduplication, merging names that differ only by case, renames rewrite every reference, every `{{var}}` is defined, and secret values are rejected and never exported.
- Output: both files validate against the vendored Postman collection v2.1.0 JSON schema (`tests/fixtures/postman/collection-v2.1.0.json`), and an environment shape check passes. Two builds are byte-identical. IDs stay the same across exports.
- API: CRUD, a 409 on a duplicate name, preview, export headers and zip contents, the 422 paths, changed and missing after a re-sync, and `/api/v1` parity.

**Golden files:** `tests/golden/postman/` holds one APS selection (2LO, 3LO, mixed) and one OpenAPI selection, refreshed with `--update-golden`.

**Frontend:** vitest for the builder model (basket order, folder grouping, URL state); `web/e2e/postman.journey.spec.ts` covering build, save, download and re-open, with axe checks.

**Manual (owner):** import into Postman desktop, run one 2-legged and one 3-legged request against a real APS app, and confirm the token caching.

Dev dependency: add `jsonschema` to the dev extras (it is not installed now).

## 9. Deferred

- Chained test scripts that set IDs from responses.
- A "Run first" folder.
- Automatic handling of the `b.` prefix on ACC and BIM 360 account and project IDs.
- Inbox events for "a saved collection's endpoint changed".
- An MCP `build_postman_collection` tool.
- Importing Postman collections.
- Postman cloud API sync.
- GraphQL pages.

## 10. Differences between this plan and the build

- **Hashes:** the enrichment fields are always excluded from the content and normalized hashes, not only when empty (a spec with servers would otherwise change every hash). A change to a server URL or an example is therefore not itself a change row; the fields appear on a stored page only when it changes for another reason. Pages stored before A9 have no server address until then (the guide lists it as a known limit).
- **Names** are unique ignoring case (`COLLATE NOCASE`).
- **Item state:** `missing` means the page is not in the registry, is removed, or has no current version. `changed` is only reported for a page that has been exported before.
- **Editing** a saved collection keeps the exported version of each page that stays in it.
- **Catalogue paging** uses `limit` and `offset`, as the other list endpoints do, not a cursor.
- **Errors:** a build problem is a 422 with `detail.message` and `detail.problems`. Export returns an `X-Postman-Warnings` count. The app-wide validation handler no longer echoes submitted values (a rejected secret came straight back in the response).
- **Export** records the exported versions only after a successful build; a failed export marks nothing.
- **Variables:** a user value for a variable that has a generated default cannot be cleared back to empty.
- **Not done:** the manual Postman desktop run (section 8), and `npm run generate:api` types; the UI uses hand-written types in `web/src/api/endpoints.ts`, as the Inbox does.
