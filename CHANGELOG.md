# Changelog

All notable changes to APIRipple are documented here. Versioning follows PEP 440 in Python (`1.0.0a1`) and SemVer on desktop bundles (`1.0.0-alpha.1`).

## [1.0.0-alpha.1] — unreleased

### Added

- Pipeline control center (behind `feature_cms_push`, off by default): a **Pipeline** page to preview and push machine-sourced documentation data into the aps-platform-solutions CMS by driving the companion aps-hydration tool. New settings `hydration_repo_path`, `cms_repo_path`, `node_path`; `cms_preview`/`cms_push` jobs; `/api/cms/*` routes; a `cms_pipeline` audit table (migration 015). See [docs/guide/cms-push.md](docs/guide/cms-push.md).
- Parser-upgrade baselines: diffs after a parser version change are recorded but hidden from the Today feed (`origin: parser_upgrade`).
- Today feed shows only changes with displayable before/after evidence; full rows remain in History.
- `feature_experimental` flag (default off) for briefs and related v6 P2 surfaces.

### Fixed

- Portal link rewriter no longer doubles `/en/docs` when the base URL already includes it.
- Job worker and reparse failures are logged; broken `sources.yaml` is warned when building fetch allowlists.
- CLI and `migrate v2` reconfigure Windows consoles to UTF-8 so Rich output no longer fails on cp437.
- User agent and docs point at `Sukbuk/api-ripple`; Anthropic model id overridable via `APIRIPPLE_ANTHROPIC_MODEL`.

### Changed

- Package version source is `pyproject.toml` `1.0.0a1`; FastAPI and OpenAPI export the same value.
- `aps_toc` adapter version 2 (pairs with parser 2.1.0 semantics).
