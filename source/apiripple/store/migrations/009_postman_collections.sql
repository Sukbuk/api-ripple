-- A9: saved Postman collection definitions (docs/plan/v4/37-postman-collections.md section 5).
-- A definition is a selection plus settings. It never holds a secret value and never holds the
-- generated files; those are built from the current documents each time they are exported.
CREATE TABLE postman_collections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    description TEXT NOT NULL DEFAULT '',
    settings_json TEXT NOT NULL DEFAULT '{}',   -- folder strategy, auth override, variable overrides
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    last_exported_at TEXT
);

CREATE TABLE postman_collection_items (
    collection_id INTEGER NOT NULL REFERENCES postman_collections(id) ON DELETE CASCADE,
    page_id TEXT NOT NULL,
    position INTEGER NOT NULL,
    folder_override TEXT,
    name_override TEXT,
    exported_content_hash TEXT,                 -- the page version last exported; NULL before then
    PRIMARY KEY (collection_id, page_id)
);

CREATE INDEX idx_postman_items_page ON postman_collection_items(page_id);
