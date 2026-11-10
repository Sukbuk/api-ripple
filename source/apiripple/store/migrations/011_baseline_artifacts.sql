-- v6 P0.1 (second pass, after rehearsal on a copy of the real database). 010 flagged reparse rows.
-- Two more kinds of row are not upstream changes:
--   1. a legacy first-discovery row: "New page discovered" that was never classified (runs 1, 4, 6);
--   2. a status-code parser artifact: "- status code 201Created removed" paired with
--      "+ status code 201" on the same page and run (the old parser glued the text on).
-- Still reversible: UPDATE changes SET is_baseline = 0.
UPDATE changes SET is_baseline = 1
WHERE technical_risk = 'unknown' AND change_type = 'page'
  AND json_extract(detail_json, '$.message') = 'New page discovered';

UPDATE changes SET is_baseline = 1
WHERE change_type = 'status'
  AND (
    (json_extract(detail_json, '$.message') GLOB '- status code [0-9][0-9][0-9][A-Za-z]* removed'
     AND EXISTS (
        SELECT 1 FROM changes d
        WHERE d.run_id = changes.run_id AND d.page_key = changes.page_key
          AND d.change_type = 'status'
          AND json_extract(d.detail_json, '$.message')
              = '+ status code ' || substr(json_extract(changes.detail_json, '$.message'), 15, 3)))
    OR
    (json_extract(detail_json, '$.message') GLOB '+ status code [0-9][0-9][0-9]'
     AND EXISTS (
        SELECT 1 FROM changes d
        WHERE d.run_id = changes.run_id AND d.page_key = changes.page_key
          AND d.change_type = 'status'
          AND json_extract(d.detail_json, '$.message') GLOB
              '- status code ' || substr(json_extract(changes.detail_json, '$.message'), 15, 3)
              || '[A-Za-z]* removed'))
  );
