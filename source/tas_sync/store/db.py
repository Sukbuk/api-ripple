from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS pages (
    page_key TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    cdn_source TEXT NOT NULL,
    portal_url TEXT,
    display_name TEXT,
    etag TEXT,
    last_modified TEXT,
    content_hash TEXT,
    first_seen TEXT NOT NULL,
    last_changed TEXT NOT NULL,
    last_fetched TEXT
);

CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    page_key TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    model_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    pages_total INTEGER DEFAULT 0,
    pages_ok INTEGER DEFAULT 0,
    pages_not_modified INTEGER DEFAULT 0,
    pages_failed INTEGER DEFAULT 0,
    summary_json TEXT
);

CREATE TABLE IF NOT EXISTS changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    page_key TEXT NOT NULL,
    change_type TEXT NOT NULL,
    detail_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_snapshots_page ON snapshots(page_key, id DESC);
CREATE INDEX IF NOT EXISTS idx_changes_run ON changes(run_id);
"""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def page_key(source_id: str, cdn_source: str) -> str:
    return hashlib.sha256(f"{source_id}:{cdn_source}".encode()).hexdigest()[:32]


class Store:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    def get_page(self, key: str) -> sqlite3.Row | None:
        with self.connect() as conn:
            return conn.execute("SELECT * FROM pages WHERE page_key = ?", (key,)).fetchone()

    def upsert_page(
        self,
        key: str,
        *,
        source_id: str,
        cdn_source: str,
        portal_url: str,
        display_name: str,
        etag: str | None,
        last_modified: str | None,
        content_hash: str,
        content_changed: bool,
    ) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT first_seen, last_changed, content_hash FROM pages WHERE page_key = ?",
                (key,),
            ).fetchone()
            first_seen = existing["first_seen"] if existing else now
            if existing is None:
                last_changed = now
            elif content_changed:
                last_changed = now
            else:
                last_changed = existing["last_changed"]

            conn.execute(
                """
                INSERT INTO pages (
                    page_key, source_id, cdn_source, portal_url, display_name,
                    etag, last_modified, content_hash, first_seen, last_changed, last_fetched
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(page_key) DO UPDATE SET
                    source_id=excluded.source_id,
                    cdn_source=excluded.cdn_source,
                    portal_url=excluded.portal_url,
                    display_name=excluded.display_name,
                    etag=excluded.etag,
                    last_modified=excluded.last_modified,
                    content_hash=excluded.content_hash,
                    last_fetched=excluded.last_fetched,
                    last_changed=excluded.last_changed
                """,
                (
                    key,
                    source_id,
                    cdn_source,
                    portal_url,
                    display_name,
                    etag,
                    last_modified,
                    content_hash,
                    first_seen,
                    last_changed,
                    now,
                ),
            )

    def touch_not_modified(
        self,
        key: str,
        *,
        etag: str | None,
        last_modified: str | None,
    ) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE pages SET etag = ?, last_modified = ?, last_fetched = ?
                WHERE page_key = ?
                """,
                (etag, last_modified, now, key),
            )

    def save_snapshot(self, key: str, content_hash: str, model: dict[str, Any]) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO snapshots (page_key, content_hash, model_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (key, content_hash, json.dumps(model), utc_now_iso()),
            )

    def latest_snapshot(self, key: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT model_json FROM snapshots
                WHERE page_key = ? ORDER BY id DESC LIMIT 1
                """,
                (key,),
            ).fetchone()
            if not row:
                return None
            return json.loads(row["model_json"])

    def previous_snapshot(self, key: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT model_json FROM snapshots
                WHERE page_key = ? ORDER BY id DESC LIMIT 1 OFFSET 1
                """,
                (key,),
            ).fetchone()
            if not row:
                return None
            return json.loads(row["model_json"])

    def start_run(self) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                "INSERT INTO runs (started_at, status) VALUES (?, ?)",
                (utc_now_iso(), "running"),
            )
            return int(cur.lastrowid)

    def finish_run(
        self,
        run_id: int,
        *,
        status: str,
        pages_total: int,
        pages_ok: int,
        pages_not_modified: int,
        pages_failed: int,
        summary: dict[str, Any],
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE runs SET finished_at = ?, status = ?, pages_total = ?,
                pages_ok = ?, pages_not_modified = ?, pages_failed = ?, summary_json = ?
                WHERE id = ?
                """,
                (
                    utc_now_iso(),
                    status,
                    pages_total,
                    pages_ok,
                    pages_not_modified,
                    pages_failed,
                    json.dumps(summary),
                    run_id,
                ),
            )

    def record_change(
        self, run_id: int, key: str, change_type: str, detail: dict[str, Any]
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO changes (run_id, page_key, change_type, detail_json)
                VALUES (?, ?, ?, ?)
                """,
                (run_id, key, change_type, json.dumps(detail)),
            )

    def list_changes_for_run(self, run_id: int) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM changes WHERE run_id = ? ORDER BY id",
                (run_id,),
            ).fetchall()
            return [dict(r) for r in rows]


def content_hash_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def write_raw_snapshot(raw_dir: Path, content_hash: str, html: bytes) -> Path:
    digest = content_hash.removeprefix("sha256:")
    sub = raw_dir / digest[:2]
    sub.mkdir(parents=True, exist_ok=True)
    path = sub / f"{digest}.html"
    if not path.exists():
        path.write_bytes(html)
    return path
