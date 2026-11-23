-- C2–C5: coaching deck template profiles and saved deck projects (ROADMAP §9).
-- Template binaries live on disk under data/coaching/templates/{id}/; never in SQLite.

CREATE TABLE coaching_template_profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    description TEXT NOT NULL DEFAULT '',
    original_name TEXT NOT NULL,
    storage_rel TEXT NOT NULL,
    file_sha256 TEXT NOT NULL,
    format TEXT NOT NULL,
    inventory_json TEXT NOT NULL,
    role_mapping_json TEXT NOT NULL DEFAULT '{}',
    slide_width_emu INTEGER,
    slide_height_emu INTEGER,
    warnings_json TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE coaching_decks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    brief_json TEXT NOT NULL,
    outline_json TEXT NOT NULL,
    template_profile_id INTEGER REFERENCES coaching_template_profiles(id) ON DELETE SET NULL,
    postman_collection_id INTEGER REFERENCES postman_collections(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX idx_coaching_decks_template ON coaching_decks(template_profile_id);
CREATE INDEX idx_coaching_decks_postman ON coaching_decks(postman_collection_id);