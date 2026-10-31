-- A2: domains, sources and targets (docs/plan/v4/32-target-architecture.md section 4)
CREATE TABLE domains (
    id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    tags_json TEXT NOT NULL DEFAULT '[]',
    vault_folder TEXT NOT NULL UNIQUE,
    defaults_json TEXT NOT NULL DEFAULT '{}',
    schedule_json TEXT,
    enabled INTEGER NOT NULL DEFAULT 1,
    archived_at TEXT,
    revision INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE sources (
    id TEXT PRIMARY KEY,
    domain_id TEXT NOT NULL REFERENCES domains(id),
    display_name TEXT NOT NULL,
    adapter TEXT NOT NULL,
    adapter_config_json TEXT NOT NULL DEFAULT '{}',
    policy_json TEXT NOT NULL DEFAULT '{}',
    schedule_json TEXT,
    vault_subfolder TEXT NOT NULL,
    allowed_hosts_json TEXT NOT NULL DEFAULT '[]',
    scope_json TEXT,
    enabled INTEGER NOT NULL DEFAULT 1,
    archived_at TEXT,
    revision INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(domain_id, vault_subfolder)
);

CREATE INDEX idx_sources_domain ON sources(domain_id);

CREATE TABLE source_targets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL REFERENCES sources(id),
    role TEXT NOT NULL,
    url TEXT NOT NULL,
    url_canonical TEXT NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    enabled INTEGER NOT NULL DEFAULT 1,
    position INTEGER NOT NULL DEFAULT 0,
    options_json TEXT NOT NULL DEFAULT '{}',
    last_check_json TEXT,
    UNIQUE(source_id, role, url_canonical)
);

CREATE TABLE source_state (
    source_id TEXT PRIMARY KEY REFERENCES sources(id),
    last_run_id INTEGER,
    last_success_at TEXT,
    last_publish_at TEXT,
    consecutive_healthy_discoveries INTEGER NOT NULL DEFAULT 0
);

ALTER TABLE runs ADD COLUMN source_id TEXT;
ALTER TABLE runs ADD COLUMN trigger TEXT;
ALTER TABLE runs ADD COLUMN config_json TEXT;
ALTER TABLE runs ADD COLUMN adapter_version TEXT;
ALTER TABLE page_registry ADD COLUMN missing_since_run INTEGER;
CREATE INDEX IF NOT EXISTS idx_runs_source ON runs(source_id);
