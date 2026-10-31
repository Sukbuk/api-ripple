# Release notes and known limits (0.x)

## Included

Registry of domains and sources; connectors `aps_toc`, `openapi`, `url_list`, `feed`; one scheduler;
per-source runs; change intelligence (risk, evidence, watchlists, inbox, mutes, insights, briefs,
Teams cards); read-only MCP and `llms.txt`.

## Known limits

- oasdiff has been tested only against a stand-in. Turn it on by default only after the
  10 to 20 pair proof of concept.
- A removed operation is archived, but is not yet listed in Changes as Breaking.
- Watchlists, insights and briefs have API support but no full editor in the web app yet. The Inbox
  offers Save, Reviewed, Dismiss, Insight and Mute.
- `Document` is not the stored model; OpenAPI operations are stored as page documents.
- MCP over HTTP is plain request and response, with no streaming or sessions. There is no date filter
  on `list_changes`.
- Search is `LIKE`, not ranked.
- No robots.txt handling or per-host rate limit for `url_list` beyond the client-wide limit.
- The pilot has not been run. See [the pilot protocol](../pilot/README.md).
- AI summaries are out of scope until after the pilot.
