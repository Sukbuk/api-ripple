# Concepts

- **Domain**: a product area you follow, for example "Autodesk Platform Services". It owns a vault
  folder and a default schedule.
- **Source**: one place to read from inside a domain, using one connector. A source has its own
  schedule, allowed hosts and limits.
- **Document**: one normalised item a source produces: a documentation page, one API operation from
  an OpenAPI spec, a feed entry. Every changed document becomes a new version; old versions are kept
  as evidence.
- **Change**: a recorded difference between two versions of a document. It carries an operation
  (added, modified, removed), a risk, the rule and detector that produced the risk, and links to both
  versions.
- **Risk** is what the detector proved, nothing more:

  | Label | Meaning |
  |-------|---------|
  | Breaking | A structured contract rule (oasdiff, or a native OpenAPI rule with an id) found a break. |
  | May break | A rule warning, or a documentation change that suggests a break. |
  | Compatible | A structured, non-breaking difference. |
  | Docs | Prose, examples or markup with no contract meaning. |
  | Unclassified | The detector could not tell. |

  Text, web page and feed sources can never produce "Breaking". If a contract tool is missing, the
  run says "Contract analysis unavailable"; it never says "no changes".
- **Removal**: a document is archived, and a change is recorded, only when two healthy reads in a row
  both lack it. One failed or partial read never removes anything.
- **Review state** is yours and local: new, saved, reviewed, dismissed (with a reason). It never
  changes the stored change.
- **Watchlist**: saved rules (domains, sources, path prefixes, methods, scopes, risks) that decide
  which changes count as relevant to you. Deleting one deletes nothing else.
- **Suggestion**: a page that page discovery found linked from a Web pages source's tracked pages,
  inside that domain's bounds. It stays a suggestion until you add it to a source or dismiss it.
  Discovery never adds pages by itself; see [Connectors](adapters.md#page-discovery-for-web-pages-sources).
- **Insight**: a vault note you write about changes. The tool owns the "Observed" block; you own
  everything else, and later syncs never touch your text.
