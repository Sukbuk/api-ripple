CREATE TABLE IF NOT EXISTS documents (
    content_hash TEXT PRIMARY KEY,
    parser_version TEXT NOT NULL,
    model_json TEXT NOT NULL,
    normalized_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_documents_normalized ON documents(normalized_hash);

CREATE TABLE IF NOT EXISTS page_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id TEXT NOT NULL,
    version_no INTEGER NOT NULL,
    content_hash TEXT NOT NULL,
    normalized_hash TEXT NOT NULL,
    run_id INTEGER,
    created_at TEXT NOT NULL,
    markdown TEXT,
    render_version TEXT,
    UNIQUE(page_id, version_no)
);

CREATE INDEX IF NOT EXISTS idx_page_versions_page ON page_versions(page_id, id DESC);

CREATE TABLE IF NOT EXISTS page_registry (
    page_id TEXT PRIMARY KEY,
    page_key TEXT NOT NULL UNIQUE,
    source_id TEXT NOT NULL,
    note_path TEXT,
    kind TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    current_version_id INTEGER,
    first_seen_run INTEGER,
    last_seen_run INTEGER,
    last_changed_run INTEGER,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_page_registry_source ON page_registry(source_id);
