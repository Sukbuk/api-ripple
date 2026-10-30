-- A6: change intelligence (docs/plan/v4/33-change-intelligence.md sections 4 and 5)
ALTER TABLE changes ADD COLUMN source_id TEXT;
ALTER TABLE changes ADD COLUMN operation TEXT;
ALTER TABLE changes ADD COLUMN technical_risk TEXT NOT NULL DEFAULT 'unknown';
ALTER TABLE changes ADD COLUMN risk_basis TEXT;
ALTER TABLE changes ADD COLUMN detector TEXT;
ALTER TABLE changes ADD COLUMN entity_ref TEXT;
ALTER TABLE changes ADD COLUMN field_path TEXT;
ALTER TABLE changes ADD COLUMN before_version_id INTEGER;
ALTER TABLE changes ADD COLUMN after_version_id INTEGER;
ALTER TABLE changes ADD COLUMN fingerprint TEXT;
ALTER TABLE changes ADD COLUMN review_status TEXT NOT NULL DEFAULT 'new';
ALTER TABLE changes ADD COLUMN review_reason TEXT;
ALTER TABLE changes ADD COLUMN reviewed_at TEXT;
ALTER TABLE changes ADD COLUMN insight_note TEXT;

-- Legacy rows keep detail_json. Operation and source come from what is already stored; the
-- risk is filled by the Python backfill (apiripple.intel.backfill), which can read the rule.
UPDATE changes SET
    operation = CASE json_extract(detail_json, '$.event')
        WHEN 'added' THEN 'added'
        WHEN 'removed' THEN 'removed'
        WHEN 'info' THEN 'info'
        ELSE 'modified' END,
    source_id = (SELECT p.source_id FROM pages p WHERE p.page_key = changes.page_key),
    entity_ref = json_extract(detail_json, '$.path'),
    field_path = json_extract(detail_json, '$.path');

CREATE INDEX idx_changes_scope ON changes(source_id, technical_risk, review_status, id DESC);
-- One occurrence per (fingerprint, version it was computed from). A first run has no earlier
-- version, so the run id stands in. Legacy rows have no fingerprint and are never in conflict.
CREATE UNIQUE INDEX idx_changes_occurrence
    ON changes(fingerprint, COALESCE(before_version_id, -run_id));

CREATE TABLE watchlists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    rules_json TEXT NOT NULL,
    last_seen_change_id INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

ALTER TABLE notification_rules ADD COLUMN watchlist_id INTEGER;

-- A mute hides rows for a stated scope until it expires; it is never permanent.
CREATE TABLE change_mutes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scope_kind TEXT NOT NULL,      -- page_key | entity_ref | rule
    scope_value TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- M6 watchlist items become the default watchlist.
INSERT INTO watchlists (name, notes, rules_json, created_at, updated_at)
SELECT 'My watchlist', 'Migrated from the earlier watch list.',
    json_object(
        'sources', (SELECT json_group_array(value) FROM watchlist_items WHERE kind = 'source_id'),
        'page_keys', (SELECT json_group_array(value) FROM watchlist_items WHERE kind = 'page_key'),
        'scopes', (SELECT json_group_array(value) FROM watchlist_items WHERE kind = 'scope')),
    strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), strftime('%Y-%m-%dT%H:%M:%SZ', 'now')
WHERE EXISTS (SELECT 1 FROM watchlist_items);
