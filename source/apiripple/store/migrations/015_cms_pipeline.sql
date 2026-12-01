-- CC (ROADMAP §10): audit log for the pipeline control center's previews and pushes.
-- A dedicated table, not the jobs or runs tables: job logs are pruned at 14 days, the Runs UI filters
-- kind='sync', and runs rows are closed as 'interrupted' on shutdown. An audit log must outlive all three.
-- Refused attempts are recorded too, so the history shows what did not happen and why.

CREATE TABLE cms_pipeline (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER,
    kind TEXT NOT NULL,                       -- 'preview' | 'push'
    status TEXT NOT NULL,                      -- completed | failed | cancelled | refused
    started_at TEXT NOT NULL,
    finished_at TEXT,
    bundle_run_id INTEGER,
    manifest_sha256 TEXT,
    cms_fingerprint_before TEXT,
    cms_fingerprint_after TEXT,
    files_added INTEGER NOT NULL DEFAULT 0,
    files_changed INTEGER NOT NULL DEFAULT 0,
    breaking_count INTEGER NOT NULL DEFAULT 0,
    unmapped_count INTEGER NOT NULL DEFAULT 0,
    acknowledged INTEGER NOT NULL DEFAULT 0,
    summary_json TEXT NOT NULL DEFAULT '{}',
    pr_markdown TEXT NOT NULL DEFAULT '',
    actor TEXT NOT NULL DEFAULT 'ui',
    error_code TEXT,
    error_message TEXT
);

CREATE INDEX idx_cms_pipeline_started ON cms_pipeline(started_at DESC);
