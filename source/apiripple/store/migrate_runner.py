from __future__ import annotations

import hashlib
import re
import sqlite3
from pathlib import Path

from apiripple.store.db import utc_now_iso

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"

_FILE_RE = re.compile(r"^(\d{3})_.+\.sql$")


class MigrationChecksumError(RuntimeError):
    """An applied migration file was edited after it ran."""


def discover_migrations() -> dict[int, Path]:
    """Numbered ``NNN_name.sql`` files in the migrations folder, by version."""
    found: dict[int, Path] = {}
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        m = _FILE_RE.match(path.name)
        if m:
            found[int(m.group(1))] = path
    return found


def _checksum(sql: str) -> str:
    return hashlib.sha256(sql.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def _backup_db(conn: sqlite3.Connection) -> Path | None:
    path = Path(conn.execute("PRAGMA database_list").fetchone()[2])
    if not path.is_file():
        return None
    backup = path.parent / "backups" / f"pre-migration-{path.name}"
    backup.parent.mkdir(parents=True, exist_ok=True)
    dest = backup.with_suffix(backup.suffix + f".{utc_now_iso().replace(':', '')}")
    import shutil

    shutil.copy2(path, dest)
    return dest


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
    columns = {r[1] for r in conn.execute("PRAGMA table_info(schema_migrations)")}
    if "checksum" not in columns:
        conn.execute("ALTER TABLE schema_migrations ADD COLUMN checksum TEXT")
    recorded = {
        int(r[0]): r[1] for r in conn.execute("SELECT version, checksum FROM schema_migrations")
    }
    files = discover_migrations()
    newly: list[int] = []
    pending: list[int] = []
    for version in sorted(files):
        sql = files[version].read_text(encoding="utf-8")
        digest = _checksum(sql)
        if version in recorded:
            if recorded[version] is None:
                conn.execute(
                    "UPDATE schema_migrations SET checksum = ? WHERE version = ?",
                    (digest, version),
                )
            elif recorded[version] != digest:
                raise MigrationChecksumError(
                    f"{files[version].name} changed after it was applied; add a new migration instead"  # noqa: E501
                )
            continue
        pending.append(version)

    # R10: one backup per upgrade batch; skip on a brand-new empty database.
    if pending and recorded:
        _backup_db(conn)

    for version in pending:
        sql = files[version].read_text(encoding="utf-8")
        digest = _checksum(sql)
        conn.executescript(sql)
        conn.execute(
            "INSERT INTO schema_migrations (version, applied_at, checksum) VALUES (?, ?, ?)",
            (version, utc_now_iso(), digest),
        )
        newly.append(version)
    _ensure_pages_page_id_column(conn)
    return newly


def _ensure_pages_page_id_column(conn: sqlite3.Connection) -> None:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(pages)")}
    if "page_id" not in cols:
        conn.execute("ALTER TABLE pages ADD COLUMN page_id TEXT")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_pages_page_id ON pages(page_id)")
