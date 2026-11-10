-- v6 P0.1: baseline rows are recorded but kept out of the Inbox, counts, digests and notifications.
-- A baseline row is not an upstream change: a reparse (the parser diffing against itself, origin
-- "tool"), or a legacy first-sync row that was never classified. The flag is reversible:
-- UPDATE changes SET is_baseline = 0 restores every row to the feed.
ALTER TABLE changes ADD COLUMN is_baseline INTEGER NOT NULL DEFAULT 0;

UPDATE changes SET is_baseline = 1
WHERE json_extract(detail_json, '$.origin') = 'tool'
   OR run_id IN (SELECT id FROM runs WHERE kind = 'reparse')
   OR (technical_risk = 'unknown' AND fingerprint IS NULL);

CREATE INDEX idx_changes_baseline ON changes(is_baseline, id DESC);
