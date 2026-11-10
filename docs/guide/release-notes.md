# Release notes and known limits (0.x)

## Included

Registry of domains and sources; connectors `aps_toc`, `openapi`, `url_list`, `feed`; one scheduler;
per-source runs; change intelligence (risk, evidence, watchlists, inbox, mutes, insights, briefs,
Teams cards); read-only MCP and `llms.txt`; Postman collections built from selected endpoints
([guide](postman-collections.md)).

## Known limits

- oasdiff has been tested only against a stand-in. Turn it on by default only after the
  10 to 20 pair proof of concept.
- A removal is recorded as a change only after two healthy reads both lack the document. It has the
  earlier version as evidence and no later version, so the Inbox shows "Evidence unavailable" for the
  diff. A removed OpenAPI operation is Breaking; a removed APS endpoint page is May break.
- The Inbox edits watchlists, lists groups and mutes, and previews insights. Watchlist notes and tags
  are API only, and there is no brief builder in the web app yet.
- `Document` is not the stored model; OpenAPI operations are stored as page documents.
- MCP over HTTP is plain request and response, with no streaming or sessions. `list_changes` takes
  `risk` and `since` (an ISO date compared with the run start).
- Postman collections: IDs are passed between requests only from a saved JSON example into a path
  variable, and the `b.` form of an ID is read from the wording of the page. OpenAPI endpoints
  stored before this feature have no server address until the spec file is downloaded again.
- Search is `LIKE`, not ranked.
- No robots.txt handling or per-host rate limit for `url_list` beyond the client-wide limit.
- The pilot has not been run. See [the pilot protocol](../pilot/README.md).
- AI summaries are out of scope until after the pilot.
