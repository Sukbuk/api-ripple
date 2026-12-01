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

## Page discovery for Web pages sources

A `url_list` source reads only the pages you list. Page discovery suggests more pages from the same
site, so the list can grow without you hunting for new pages. It is off by default and has two
switches: **Settings > Sync & features > Page discovery** turns the feature on for the app, and the
**Page discovery** card on each domain page turns it on for that domain.

How it stays bounded:

- **No requests.** A scan reads the copies of pages already synced. It never fetches anything,
  suggested pages included.
- **One hop.** Suggestions come only from links in pages you already track, never from links in a
  suggestion.
- **Your hosts only.** A link must point at a host the source already may read.
- **Your folders only.** By default a link must sit in the deepest folder shared by the source's
  tracked pages on that host; the card shows this folder. Under **Bounds** you can list folders to
  use instead ("Only these folders") and folders to skip ("Never these folders"). Queries and
  fragments are dropped, and links to files such as PDFs or images are skipped.
- **Limits.** At most 25 new suggestions per scan by default (you can set 1 to 100), at most 100
  suggestions waiting per domain, and a source never grows past its 100-page limit.
- **Suggest only.** Nothing is added until you accept it. A dismissed page is remembered and never
  suggested again.

A scan runs after each successful sync of a Web pages source in a domain with discovery on, and the
run notes how many pages were suggested. **Scan now** on the card runs one straight away. Pick
suggestions in the table and choose **Add** or **Dismiss**, one at a time or in bulk; when a domain
has more than one Web pages source you can choose which source a page joins. An added page is read
on the next sync. Its first read sets its baseline, so it does not appear as a change in the feed.

## Optional: oasdiff

If `oasdiff` (major version 1) is on your `PATH` or set in settings, OpenAPI sources use it for
contract classification. Without it you get the built-in rules and a visible notice. The oasdiff
integration has not yet been run against the real tool; see [release notes](release-notes.md).
