from __future__ import annotations

import sqlite3
from pathlib import Path

from tas_sync.store.db import utc_now_iso

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"

# version -> sql filename
MIGRATION_FILES: dict[int, str] = {
    2: "002_v2_documents.sql",
    3: "003_vault_writer.sql",
    4: "004_runs_scope.sql",
}


def apply_sql_migrations(conn: sqlite3.Connection) -> list[int]:
    """Apply numbered SQL migrations; returns versions applied this call."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL
        )
        """
    )
    applied_rows = conn.execute("SELECT version FROM schema_migrations").fetchall()
    applied = {int(r[0]) for r in applied_rows}
    newly: list[int] = []
    for version in sorted(MIGRATION_FILES):
        if version in applied:
            continue
        path = MIGRATIONS_DIR / MIGRATION_FILES[version]
        sql = path.read_text(encoding="utf-8")
        conn.executescript(sql)
        conn.execute(
            "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
            (version, utc_now_iso()),
        )
        newly.append(version)
    _ensure_pages_page_id_column(conn)
    return newly


def _ensure_pages_page_id_column(conn: sqlite3.Connection) -> None:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(pages)")}
    if "page_id" not in cols:
        conn.execute("ALTER TABLE pages ADD COLUMN page_id TEXT")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_pages_page_id ON pages(page_id)")
