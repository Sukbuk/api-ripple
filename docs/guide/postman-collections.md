# Postman collections

Build a Postman collection from the API endpoints you have synced. Open **Library**, then **Postman
collections**, then **New collection**.

## Build one

1. **Endpoints.** Search and filter the HTTP endpoints from every source (by name, path, API,
   source, method or authentication). Tick the ones you want. They appear on the right in the order
   they will have in the collection; move them up or down, or remove them.
2. **Settings.** Name the collection (the name is also used for the downloaded files), add a
   description, choose how folders are laid out, and check the authentication and variables.
3. **Review and download.** Check the summary, the warnings and the folder tree, then **Save
   collection**. Downloads appear once the saved version matches what you see.

You get two files, in one `.zip` or one at a time:

- `<name>.postman_collection.json`: the requests.
- `<name>.postman_environment.json`: the variables.

In Postman, import both, then select the environment.

## What is in the collection

- **Requests** use `{{base_url}}` for the server and `:param` path variables bound to environment
  variables. Optional query parameters and headers are included but switched off.
- **Bodies** come from the first of: an example in the OpenAPI document, the data in the page's curl
  sample, or a skeleton built from the documented fields. A token in a sample is never copied.
- **Descriptions** give the endpoint's text, its authentication and scopes, and a link to the page.
- **Examples**: a JSON response sample on the page becomes a saved example.
- **Folders**: by API then resource (default), by API only, or none. Names are made unique within a
  folder. Ids are stable, so importing a new download updates the collection in Postman instead of
  adding a second copy.

## Authentication

By default it follows what each page says:

| The endpoints need | The collection uses |
|---|---|
| A user token (3-legged) | Postman's OAuth 2.0 helper (authorization code) with the combined scopes |
| An app token (2-legged), optional, or do not say | A bearer token, fetched by a script that keeps it until a minute before it expires |
| Both | The bearer token for the collection; requests that need a user get the OAuth 2.0 helper |
| No authentication | Nothing |

You can override this: app token for everything, user token for everything, or a token you paste in
yourself. Endpoints that need no authentication always stay without it.

After importing, fill in `client_id` and `client_secret` from your APS app. For user tokens, add
`callback_url` (default `https://oauth.pstmn.io/v1/callback`) as a callback URL on the APS app, then
use **Get New Access Token** on the collection's Authorization tab.

## Variables

The environment holds `base_url`, the authentication values, `region` (when an endpoint takes a
region) and one variable for each path parameter, such as `projectId`. In **Settings** you can set a
value, rename a variable (every reference changes with it) or add your own.

**Secrets are never saved and never downloaded with a value.** `client_secret` and `access_token`
are always secret: the app refuses a value for them. Enter them in Postman.

## Saved collections

A saved collection is a selection and settings, not the files. Each download is built from the
documentation as it is now. The list shows, as text:

- **changed**: a page changed since you last downloaded it. Download again to get the change.
- **no longer in the documentation**: a page was removed. It is left out of the download, with a
  warning, and stays in your selection so you can see it.

## Known limits

- OpenAPI endpoints synced before this feature have no stored server address, so they use
  `{{base_url}}` (with a warning). They gain one the next time their page changes.
- Parameter locations are only known for OpenAPI endpoints. For APS pages, a name that appears in
  the path is a path parameter and every other documented parameter is a query parameter.
- Request bodies from a field list are skeletons with placeholder values. Check them against the page.
- There are no scripts that pass IDs from one response to the next request.
- ACC and BIM 360 IDs that need or lack the `b.` prefix are not converted. Enter the form each
  endpoint's page asks for.
- At most 1,000 endpoints in a collection.
