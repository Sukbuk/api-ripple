CREATE TABLE IF NOT EXISTS vault_manifest (
    note_path TEXT PRIMARY KEY,
    page_id TEXT,
    owner TEXT NOT NULL DEFAULT 'tool',
    generated_sha TEXT,
    written_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_vault_manifest_page ON vault_manifest(page_id);

CREATE TABLE IF NOT EXISTS note_index (
    note_path TEXT PRIMARY KEY,
    title TEXT,
    kind TEXT,
    mtime REAL NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS note_fts USING fts5(
    note_path UNINDEXED,
    title,
    body,
    tokenize='porter'
);

CREATE TABLE IF NOT EXISTS note_links (
    src TEXT NOT NULL,
    dst TEXT NOT NULL,
    PRIMARY KEY (src, dst)
);

CREATE TABLE IF NOT EXISTS vault_conflicts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    note_path TEXT NOT NULL,
    page_id TEXT,
    detected_at TEXT NOT NULL,
    saved_path TEXT NOT NULL,
    resolved INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_vault_conflicts_path ON vault_conflicts(note_path);
