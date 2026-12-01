-- Page discovery for Web pages sources (ROADMAP §11, decision D-23)
ALTER TABLE domains ADD COLUMN discovery_json TEXT;
ALTER TABLE domains ADD COLUMN discovery_scan_json TEXT;

CREATE TABLE source_candidates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    domain_id TEXT NOT NULL REFERENCES domains(id),
    source_id TEXT NOT NULL REFERENCES sources(id),
    url TEXT NOT NULL,
    url_canonical TEXT NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    inlinks INTEGER NOT NULL DEFAULT 0,
    seen_from_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'open',
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    decided_at TEXT,
    UNIQUE(domain_id, url_canonical)
);

CREATE INDEX idx_source_candidates_domain ON source_candidates(domain_id, status);
