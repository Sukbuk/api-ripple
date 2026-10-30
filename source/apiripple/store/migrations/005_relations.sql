CREATE TABLE IF NOT EXISTS doc_relations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    from_doc_id TEXT NOT NULL,
    rel_type TEXT NOT NULL,
    to_ref TEXT NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE(from_doc_id, rel_type, to_ref)
);

CREATE INDEX IF NOT EXISTS idx_doc_relations_from ON doc_relations(from_doc_id);
CREATE INDEX IF NOT EXISTS idx_doc_relations_to ON doc_relations(to_ref);
