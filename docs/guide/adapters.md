# Connectors

| Connector | Reads | One document is | Strongest risk it can claim |
|-----------|-------|-----------------|-----------------------------|
| `aps_toc` | An Autodesk developer portal table of contents and its pages | A documentation page | May break |
| `openapi` | One OpenAPI 3.0 or 3.1 file (JSON or YAML) at a URL | One operation, `METHOD /path` | Breaking (native rules, or oasdiff when installed) |
| `url_list` | Up to 100 pages you list | A page of readable text | Docs |
| `feed` | RSS, Atom or GitHub releases | One entry | Unclassified |

## Safety rules that apply to every connector

- Only hosts you tick are contacted. Redirects to other hosts are refused.
- Private and loopback addresses are refused unless a source is explicitly local.
- External `$ref` entries in a spec are reported, never fetched.
- Swagger 2.0 files are refused with a reason.

## Optional: oasdiff

If `oasdiff` (major version 1) is on your `PATH` or set in settings, OpenAPI sources use it for
contract classification. Without it you get the built-in rules and a visible notice. The oasdiff
integration has not yet been run against the real tool; see [release notes](release-notes.md).
