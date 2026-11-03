from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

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

CREATE TABLE IF NOT EXISTS entities (
    id TEXT PRIMARY KEY,
    entity_type TEXT NOT NULL,
    label TEXT NOT NULL,
    page_key TEXT,
    props_json TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    last_changed TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS edges (
    id TEXT PRIMARY KEY,
    edge_type TEXT NOT NULL,
    src_id TEXT NOT NULL,
    dst_id TEXT NOT NULL,
    page_key TEXT,
    props_json TEXT NOT NULL,
    first_seen TEXT NOT NULL,
    last_changed TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_entities_type ON entities(entity_type);
CREATE INDEX IF NOT EXISTS idx_edges_src ON edges(src_id);
CREATE INDEX IF NOT EXISTS idx_edges_dst ON edges(dst_id);
CREATE INDEX IF NOT EXISTS idx_edges_type ON edges(edge_type);

CREATE VIRTUAL TABLE IF NOT EXISTS entity_fts USING fts5(
    entity_id UNINDEXED,
    label,
    body,
    tokenize='porter'
);

CREATE TABLE IF NOT EXISTS run_progress (
    run_id INTEGER PRIMARY KEY,
    pages_done INTEGER DEFAULT 0,
    pages_total INTEGER DEFAULT 0,
    message TEXT,
    cancelled INTEGER DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS app_state (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ui_prefs (
    key TEXT PRIMARY KEY,
    value_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    status TEXT NOT NULL,
    params_json TEXT NOT NULL,
    progress_json TEXT NOT NULL,
    run_id INTEGER,
    message TEXT,
    cancelled INTEGER DEFAULT 0,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);

CREATE TABLE IF NOT EXISTS job_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL,
    ts TEXT NOT NULL,
    level TEXT NOT NULL,
    message TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_job_logs_job ON job_logs(job_id, id);
"""


def utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def page_key(source_id: str, cdn_source: str) -> str:
    return hashlib.sha256(f"{source_id}:{cdn_source}".encode()).hexdigest()[:32]


def escape_like(raw: str) -> str:
    """Escape % and _ for SQL LIKE with ESCAPE '\\'."""
    return raw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def escape_fts_query(raw: str, max_len: int = 120) -> str:
    """Tokenize user input for FTS5 MATCH (quoted tokens, operators stripped)."""
    q = raw.strip()[:max_len]
    if not q:
        return ""
    q = re.sub(r'[*:"()^]', " ", q)
    tokens = [t for t in q.split() if t]
    if not tokens:
        return ""
    safe = []
    for t in tokens:
        t = t.replace('"', "")
        if t:
            safe.append(f'"{t}"')
    return " ".join(safe)


def entity_id(entity_type: str, natural_key: dict[str, Any]) -> str:
    payload = json.dumps(natural_key, sort_keys=True)
    digest = hashlib.sha256(payload.encode()).hexdigest()[:16]
    return f"{entity_type}:{digest}"


def edge_id(edge_type: str, src_id: str, dst_id: str, props: dict[str, Any] | None = None) -> str:
    payload = json.dumps(
        {"t": edge_type, "s": src_id, "d": dst_id, "p": props or {}},
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode()).hexdigest()[:24]


class Store:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.bulk_mode: bool = False

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=15000")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.executescript(SCHEMA)
            self._migrate_schema(conn)
            from apiripple.store.migrate_runner import apply_sql_migrations

            apply_sql_migrations(conn)
        from apiripple.intel.backfill import backfill_changes

        backfill_changes(self)

    def _migrate_schema(self, conn: sqlite3.Connection) -> None:
        job_cols = {r[1] for r in conn.execute("PRAGMA table_info(jobs)")}
        for name, typedef in (
            ("phase_key", "TEXT"),
            ("phase_index", "INTEGER"),
            ("phase_count", "INTEGER"),
            ("error_json", "TEXT"),
            ("result_json", "TEXT"),
        ):
            if name not in job_cols:
                conn.execute(f"ALTER TABLE jobs ADD COLUMN {name} {typedef}")

    @staticmethod
    def _hydrate_job_row(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["params"] = json.loads(item.pop("params_json"))
        item["progress"] = json.loads(item.pop("progress_json") or "{}")
        item["cancelled"] = bool(item.get("cancelled"))
        err = item.pop("error_json", None)
        res = item.pop("result_json", None)
        item["error"] = json.loads(err) if isinstance(err, str) and err else None
        item["result"] = json.loads(res) if isinstance(res, str) and res else None
        return item

    def recover_on_startup(self) -> None:
        with self.connect() as conn:
            self._recover_stale_runs(conn)
            self._recover_stale_jobs(conn, "interrupted on startup")

    def interrupt_on_shutdown(self) -> None:
        """Close unfinished jobs and runs so a clean exit leaves nothing marked running."""
        with self.connect() as conn:
            self._recover_stale_runs(conn)
            self._recover_stale_jobs(conn, "interrupted on shutdown")

    def _recover_stale_jobs(self, conn: sqlite3.Connection, message: str) -> None:
        now = utc_now_iso()
        conn.execute(
            """
            UPDATE jobs SET status = 'interrupted', finished_at = ?, message = ?
            WHERE status IN ('queued', 'running') AND finished_at IS NULL
            """,
            (now, message),
        )

    def _recover_stale_runs(self, conn: sqlite3.Connection) -> None:
        now = utc_now_iso()
        conn.execute(
            """
            UPDATE runs SET status = 'interrupted', finished_at = ?
            WHERE status = 'running' AND finished_at IS NULL
            """,
            (now,),
        )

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
        page_id: str | None = None,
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
                    etag, last_modified, content_hash, first_seen, last_changed, last_fetched,
                    page_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(page_key) DO UPDATE SET
                    source_id=excluded.source_id,
                    cdn_source=excluded.cdn_source,
                    portal_url=excluded.portal_url,
                    display_name=excluded.display_name,
                    etag=excluded.etag,
                    last_modified=excluded.last_modified,
                    content_hash=excluded.content_hash,
                    last_fetched=excluded.last_fetched,
                    last_changed=excluded.last_changed,
                    page_id=COALESCE(excluded.page_id, pages.page_id)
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
                    page_id,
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

    def start_run(
        self,
        *,
        kind: str = "sync",
        scope_json: dict[str, Any] | None = None,
        source_id: str | None = None,
        trigger: str | None = None,
        config_json: dict[str, Any] | None = None,
        adapter_version: str | None = None,
    ) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO runs (started_at, status, kind, scope_json,
                                  source_id, trigger, config_json, adapter_version)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    utc_now_iso(),
                    "running",
                    kind,
                    json.dumps(scope_json) if scope_json else None,
                    source_id,
                    trigger,
                    json.dumps(config_json, sort_keys=True) if config_json else None,
                    adapter_version,
                ),
            )
            return int(cur.lastrowid)

    def is_job_cancel_requested(self, job_id: int) -> bool:
        with self.connect() as conn:
            row = conn.execute("SELECT cancelled FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return bool(row and row["cancelled"])

    # -- missing-document confirmation (ARC-INV-5) ---------------------------------------

    def source_page_states(self, source_id: str) -> dict[str, int | None]:
        """``page_id -> missing_since_run`` for every live page of a source."""
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT page_id, missing_since_run FROM page_registry "
                "WHERE source_id = ? AND COALESCE(status, 'active') != 'removed'",
                (source_id,),
            ).fetchall()
        return {r["page_id"]: r["missing_since_run"] for r in rows}

    def source_pages(self, source_id: str) -> list[dict[str, Any]]:
        """Live pages of a source with what is needed to write their notes again."""
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT r.page_id, r.page_key, pg.display_name, pg.cdn_source, pg.portal_url "
                "FROM page_registry r JOIN pages pg ON pg.page_key = r.page_key "
                "WHERE r.source_id = ? AND r.status != 'removed' ORDER BY r.page_id",
                (source_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def set_pages_missing(self, page_ids: list[str], run_id: int) -> None:
        with self.connect() as conn:
            conn.executemany(
                "UPDATE page_registry SET missing_since_run = ? WHERE page_id = ?",
                [(run_id, pid) for pid in page_ids],
            )

    def clear_pages_missing(self, source_id: str, page_ids: list[str] | None = None) -> None:
        """Clear the flag for ``page_ids`` (seen again), or for the whole source when ``None``."""
        with self.connect() as conn:
            if page_ids is None:
                conn.execute(
                    "UPDATE page_registry SET missing_since_run = NULL WHERE source_id = ?",
                    (source_id,),
                )
            else:
                conn.executemany(
                    "UPDATE page_registry SET missing_since_run = NULL WHERE page_id = ?",
                    [(pid,) for pid in page_ids],
                )

    def page_registry_status(self, page_id: str) -> str | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT status FROM page_registry WHERE page_id = ?", (page_id,)
            ).fetchone()
        return row["status"] if row else None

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
        self,
        run_id: int,
        key: str,
        change_type: str,
        detail: dict[str, Any],
        *,
        source_id: str | None = None,
        seq: int = 0,
    ) -> int | None:
        """Store one change with its risk, evidence link and fingerprint.

        Returns the row id, or ``None`` when the same occurrence (same fingerprint, same earlier
        version) is already stored: a rescan never adds a second row (CI-INV-3).
        """
        from apiripple.intel.baseline import is_baseline_detail
        from apiripple.intel.risk import classify, fingerprint

        cls = classify(change_type, detail)
        fp = fingerprint(key, change_type, detail, seq)
        baseline = 1 if is_baseline_detail(detail, cls.technical_risk) else 0
        with self.connect() as conn:
            before = conn.execute(
                "SELECT current_version_id FROM page_registry WHERE page_key = ?", (key,)
            ).fetchone()
            before_id = before["current_version_id"] if before else None
            if source_id is None:
                row = conn.execute(
                    "SELECT source_id FROM pages WHERE page_key = ?", (key,)
                ).fetchone()
                source_id = row["source_id"] if row else None
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO changes (
                    run_id, page_key, change_type, detail_json, source_id, operation,
                    technical_risk, risk_basis, detector, entity_ref, field_path,
                    before_version_id, fingerprint, is_baseline
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    key,
                    change_type,
                    json.dumps(detail),
                    source_id,
                    cls.operation,
                    cls.technical_risk,
                    cls.risk_basis,
                    cls.detector,
                    cls.entity_ref,
                    cls.field_path,
                    before_id,
                    fp,
                    baseline,
                ),
            )
            return int(cur.lastrowid) if cur.rowcount else None

    def list_changes_for_run(self, run_id: int) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM changes WHERE run_id = ? ORDER BY id",
                (run_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_changes(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        run_id: int | None = None,
        from_run_id: int | None = None,
        to_run_id: int | None = None,
        change_type: str | None = None,
        source_id: str | None = None,
        severity: str | None = None,
        q: str | None = None,
        risk: str | None = None,
        since: str | None = None,
        include_baseline: bool = False,
    ) -> dict[str, Any]:
        cap = max(1, min(limit, 200))
        off = max(0, offset)
        clauses = ["1=1"]
        params: list[Any] = []
        if not include_baseline:
            clauses.append("c.is_baseline = 0")
        if run_id is not None:
            clauses.append("c.run_id = ?")
            params.append(run_id)
        if from_run_id is not None:
            clauses.append("c.run_id >= ?")
            params.append(from_run_id)
        if to_run_id is not None:
            clauses.append("c.run_id <= ?")
            params.append(to_run_id)
        if change_type:
            clauses.append("c.change_type = ?")
            params.append(change_type)
        if source_id:
            clauses.append("p.source_id = ?")
            params.append(source_id)
        if severity:
            clauses.append("json_extract(c.detail_json, '$.severity') = ?")
            params.append(severity)
        if risk:
            clauses.append("c.technical_risk = ?")
            params.append(risk)
        if since:
            # ISO date or timestamp; run start times are stored as ISO strings
            clauses.append("r.started_at >= ?")
            params.append(since)
        if q and q.strip():
            like = f"%{escape_like(q.strip()[:120])}%"
            clauses.append(
                "(p.display_name LIKE ? ESCAPE '\\' OR p.page_key LIKE ? ESCAPE '\\' OR c.page_key LIKE ? ESCAPE '\\')"
            )
            params.extend([like, like, like])
        where = " AND ".join(clauses)
        base_from = """
            FROM changes c
            LEFT JOIN pages p ON p.page_key = c.page_key
            LEFT JOIN page_registry pr ON pr.page_key = c.page_key
            LEFT JOIN runs r ON r.id = c.run_id
        """
        with self.connect() as conn:
            total = conn.execute(
                f"SELECT COUNT(*) AS n {base_from} WHERE {where}",
                params,
            ).fetchone()["n"]
            rows = conn.execute(
                f"""
                SELECT c.id, c.run_id, c.page_key, c.change_type, c.detail_json,
                       p.display_name, p.portal_url, p.source_id,
                       COALESCE(p.page_id, pr.page_id) AS page_id,
                       pr.note_path AS note_path,
                       c.operation, c.technical_risk, c.risk_basis, c.detector, c.entity_ref,
                       c.before_version_id, c.after_version_id, c.review_status,
                       c.review_reason, c.insight_note,
                       r.started_at AS run_started_at, r.finished_at AS run_finished_at
                {base_from}
                WHERE {where}
                ORDER BY c.id DESC
                LIMIT ? OFFSET ?
                """,
                (*params, cap, off),
            ).fetchall()
        items: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["detail"] = json.loads(item.pop("detail_json"))
            items.append(item)
        return {"items": items, "total": total, "limit": cap, "offset": off}

    def clear_graph(self) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM edges")
            conn.execute("DELETE FROM entities")
            conn.execute("DELETE FROM entity_fts")

    def upsert_entity(
        self,
        eid: str,
        *,
        entity_type: str,
        label: str,
        page_key: str | None,
        props: dict[str, Any],
        content_changed: bool = True,
    ) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            row = conn.execute(
                "SELECT first_seen, last_changed FROM entities WHERE id = ?", (eid,)
            ).fetchone()
            first_seen = row["first_seen"] if row else now
            if row is None or content_changed:
                last_changed = now
            else:
                last_changed = row["last_changed"]
            conn.execute(
                """
                INSERT INTO entities (id, entity_type, label, page_key, props_json, first_seen, last_changed)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    entity_type=excluded.entity_type,
                    label=excluded.label,
                    page_key=excluded.page_key,
                    props_json=excluded.props_json,
                    last_changed=excluded.last_changed
                """,
                (eid, entity_type, label, page_key, json.dumps(props), first_seen, last_changed),
            )
            if not self.bulk_mode:
                body = props.get("description") or props.get("prose") or ""
                conn.execute("DELETE FROM entity_fts WHERE entity_id = ?", (eid,))
                conn.execute(
                    "INSERT INTO entity_fts (entity_id, label, body) VALUES (?, ?, ?)",
                    (eid, label, str(body)[:8000]),
                )

    def rebuild_entity_fts(self) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM entity_fts")
            conn.execute(
                """
                INSERT INTO entity_fts (entity_id, label, body)
                SELECT id, label, substr(props_json, 1, 8000) FROM entities
                """
            )

    def replace_graph(
        self,
        entities: list[tuple[str, str, str, str | None, dict[str, Any]]],
        edges: list[tuple[str, str, str, str, str | None, dict[str, Any]]],
    ) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            entity_first_seen = {
                r["id"]: r["first_seen"]
                for r in conn.execute("SELECT id, first_seen FROM entities").fetchall()
            }
            edge_first_seen = {
                r["id"]: r["first_seen"]
                for r in conn.execute("SELECT id, first_seen FROM edges").fetchall()
            }
            conn.execute("DELETE FROM edges")
            conn.execute("DELETE FROM entities")
            conn.execute("DELETE FROM entity_fts")
            if entities:
                conn.executemany(
                    """
                    INSERT INTO entities (id, entity_type, label, page_key, props_json, first_seen, last_changed)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            eid,
                            etype,
                            label,
                            page_key,
                            json.dumps(props),
                            entity_first_seen.get(eid, now),
                            now,
                        )
                        for eid, etype, label, page_key, props in entities
                    ],
                )
            if edges:
                conn.executemany(
                    """
                    INSERT INTO edges (id, edge_type, src_id, dst_id, page_key, props_json, first_seen, last_changed)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            eid,
                            etype,
                            src,
                            dst,
                            page_key,
                            json.dumps(props),
                            edge_first_seen.get(eid, now),
                            now,
                        )
                        for eid, etype, src, dst, page_key, props in edges
                    ],
                )
            conn.execute(
                """
                INSERT INTO entity_fts (entity_id, label, body)
                SELECT id, label, substr(props_json, 1, 8000) FROM entities
                """
            )

    def count_pages(self) -> int:
        with self.connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS n FROM pages").fetchone()
            return int(row["n"]) if row else 0

    def count_graph_rows(self) -> tuple[int, int]:
        with self.connect() as conn:
            entities = int(conn.execute("SELECT COUNT(*) AS n FROM entities").fetchone()["n"])
            edges = int(conn.execute("SELECT COUNT(*) AS n FROM edges").fetchone()["n"])
            return entities, edges

    def bulk_load_graph(
        self,
        entities: list[tuple[str, str, str, str | None, dict[str, Any]]],
        edges: list[tuple[str, str, str, str, str | None, dict[str, Any]]],
    ) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.executemany(
                """
                INSERT INTO entities (id, entity_type, label, page_key, props_json, first_seen, last_changed)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    entity_type=excluded.entity_type,
                    label=excluded.label,
                    page_key=excluded.page_key,
                    props_json=excluded.props_json,
                    last_changed=excluded.last_changed
                """,
                [
                    (eid, etype, label, page_key, json.dumps(props), now, now)
                    for eid, etype, label, page_key, props in entities
                ],
            )
            conn.executemany(
                """
                INSERT INTO edges (id, edge_type, src_id, dst_id, page_key, props_json, first_seen, last_changed)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    edge_type=excluded.edge_type,
                    src_id=excluded.src_id,
                    dst_id=excluded.dst_id,
                    page_key=excluded.page_key,
                    props_json=excluded.props_json,
                    last_changed=excluded.last_changed
                """,
                [
                    (eid, etype, src, dst, page_key, json.dumps(props), now, now)
                    for eid, etype, src, dst, page_key, props in edges
                ],
            )

    def upsert_edge(
        self,
        eid: str,
        *,
        edge_type: str,
        src_id: str,
        dst_id: str,
        page_key: str | None,
        props: dict[str, Any],
    ) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            row = conn.execute("SELECT first_seen FROM edges WHERE id = ?", (eid,)).fetchone()
            first_seen = row["first_seen"] if row else now
            conn.execute(
                """
                INSERT INTO edges (id, edge_type, src_id, dst_id, page_key, props_json, first_seen, last_changed)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    edge_type=excluded.edge_type,
                    src_id=excluded.src_id,
                    dst_id=excluded.dst_id,
                    page_key=excluded.page_key,
                    props_json=excluded.props_json,
                    last_changed=excluded.last_changed
                """,
                (eid, edge_type, src_id, dst_id, page_key, json.dumps(props), first_seen, now),
            )

    def list_runs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM runs ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        out: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            raw = item.pop("scope_json", None)
            item["scope"] = json.loads(raw) if raw else None
            out.append(item)
        return out

    def get_run(self, run_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            if not row:
                return None
            item = dict(row)
            raw = item.pop("scope_json", None)
            item["scope"] = json.loads(raw) if raw else None
            return item

    def list_page_versions(self, page_id: str, limit: int = 50) -> list[dict[str, Any]]:
        cap = max(1, min(limit, 200))
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, page_id, version_no, content_hash, normalized_hash, run_id, created_at, render_version
                FROM page_versions
                WHERE page_id = ?
                ORDER BY version_no DESC
                LIMIT ?
                """,
                (page_id, cap),
            ).fetchall()
            return [dict(r) for r in rows]

    def summarize_changes(
        self,
        *,
        from_run_id: int | None = None,
        to_run_id: int | None = None,
    ) -> dict[str, Any]:
        clauses = ["c.is_baseline = 0"]
        params: list[Any] = []
        if from_run_id is not None:
            clauses.append("c.run_id >= ?")
            params.append(from_run_id)
        if to_run_id is not None:
            clauses.append("c.run_id <= ?")
            params.append(to_run_id)
        where = " AND ".join(clauses)
        with self.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT c.change_type AS category, c.detail_json
                FROM changes c
                WHERE {where}
                """,
                params,
            ).fetchall()
        by_category: dict[str, int] = {}
        by_severity: dict[str, int] = {}
        total = 0
        for row in rows:
            total += 1
            cat = row["category"] or "unknown"
            by_category[cat] = by_category.get(cat, 0) + 1
            try:
                detail = json.loads(row["detail_json"])
                sev = detail.get("severity") or "docs"
            except json.JSONDecodeError:
                sev = "docs"
            by_severity[sev] = by_severity.get(sev, 0) + 1
        return {
            "total": total,
            "by_category": by_category,
            "by_severity": by_severity,
            "from_run_id": from_run_id,
            "to_run_id": to_run_id,
        }

    def get_entity(self, eid: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT e.*, p.portal_url AS portal_url
                FROM entities e
                LEFT JOIN pages p ON p.page_key = e.page_key
                WHERE e.id = ?
                """,
                (eid,),
            ).fetchone()
            if not row:
                return None
            data = dict(row)
            data["props"] = json.loads(data.pop("props_json"))
            return data

    def entity_neighbors(self, eid: str, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT e.*, ed.edge_type, ed.props_json AS edge_props, ed.src_id, ed.dst_id
                FROM edges ed
                JOIN entities e ON e.id = CASE WHEN ed.src_id = ? THEN ed.dst_id ELSE ed.src_id END
                WHERE ed.src_id = ? OR ed.dst_id = ?
                LIMIT ?
                """,
                (eid, eid, eid, limit),
            ).fetchall()
            out: list[dict[str, Any]] = []
            for row in rows:
                item = dict(row)
                item["props"] = json.loads(item.pop("props_json"))
                item["edge_props"] = json.loads(item.pop("edge_props"))
                out.append(item)
            return out

    def query_graph(
        self,
        *,
        entity_types: list[str] | None = None,
        api: str | None = None,
        limit: int = 500,
    ) -> dict[str, Any]:
        with self.connect() as conn:
            clauses = ["1=1"]
            params: list[Any] = []
            if entity_types:
                placeholders = ",".join("?" for _ in entity_types)
                clauses.append(f"entity_type IN ({placeholders})")
                params.extend(entity_types)
            if api:
                clauses.append("props_json LIKE ?")
                params.append(f'%"{api}"%')
            where = " AND ".join(clauses)
            nodes = conn.execute(
                f"SELECT id, entity_type, label, page_key, props_json FROM entities WHERE {where} LIMIT ?",
                (*params, limit),
            ).fetchall()
            node_ids = [n["id"] for n in nodes]
            if not node_ids:
                return {"nodes": [], "edges": []}
            placeholders = ",".join("?" for _ in node_ids)
            edges = conn.execute(
                f"""
                SELECT id, edge_type, src_id, dst_id, props_json FROM edges
                WHERE src_id IN ({placeholders}) AND dst_id IN ({placeholders})
                LIMIT ?
                """,
                (*node_ids, *node_ids, limit * 4),
            ).fetchall()
            return {
                "nodes": [
                    {
                        "id": n["id"],
                        "type": n["entity_type"],
                        "label": n["label"],
                        "page_key": n["page_key"],
                        "props": json.loads(n["props_json"]),
                    }
                    for n in nodes
                ],
                "edges": [
                    {
                        "id": e["id"],
                        "type": e["edge_type"],
                        "source": e["src_id"],
                        "target": e["dst_id"],
                        "props": json.loads(e["props_json"]),
                    }
                    for e in edges
                ],
            }

    def expand_graph_subgraph(self, seed_ids: list[str], limit: int = 200) -> dict[str, Any]:
        cap = max(1, min(limit, 2000))
        node_ids: set[str] = set(seed_ids)
        frontier = list(seed_ids)
        edge_rows: list[Any] = []
        seen_edges: set[str] = set()
        while frontier and len(node_ids) < cap:
            eid = frontier.pop()
            for row in self.entity_neighbors(eid, limit=80):
                nid = str(row["id"])
                edge_id = f"{row.get('src_id')}:{row.get('edge_type')}:{row.get('dst_id')}"
                if edge_id not in seen_edges:
                    seen_edges.add(edge_id)
                    edge_rows.append(row)
                if nid not in node_ids and len(node_ids) < cap:
                    node_ids.add(nid)
                    frontier.append(nid)
        if not node_ids:
            return {"nodes": [], "edges": []}
        placeholders = ",".join("?" for _ in node_ids)
        with self.connect() as conn:
            nodes = conn.execute(
                f"SELECT id, entity_type, label, page_key, props_json FROM entities WHERE id IN ({placeholders})",
                tuple(node_ids),
            ).fetchall()
            edges = conn.execute(
                f"""
                SELECT id, edge_type, src_id, dst_id, props_json FROM edges
                WHERE src_id IN ({placeholders}) AND dst_id IN ({placeholders})
                """,
                (*node_ids, *node_ids),
            ).fetchall()
        return {
            "nodes": [
                {
                    "id": n["id"],
                    "type": n["entity_type"],
                    "label": n["label"],
                    "page_key": n["page_key"],
                    "props": json.loads(n["props_json"]),
                }
                for n in nodes
            ],
            "edges": [
                {
                    "id": e["id"],
                    "type": e["edge_type"],
                    "source": e["src_id"],
                    "target": e["dst_id"],
                    "props": json.loads(e["props_json"]),
                }
                for e in edges
            ],
        }

    def search_entities(self, query: str, limit: int = 30) -> list[dict[str, Any]]:
        fts_q = escape_fts_query(query)
        if not fts_q:
            return []
        cap = max(1, min(limit, 100))
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT e.id, e.entity_type, e.label, e.page_key, e.props_json
                FROM entity_fts f
                JOIN entities e ON e.id = f.entity_id
                WHERE entity_fts MATCH ?
                LIMIT ?
                """,
                (fts_q, cap),
            ).fetchall()
            return [
                {
                    "id": r["id"],
                    "type": r["entity_type"],
                    "label": r["label"],
                    "page_key": r["page_key"],
                    "props": json.loads(r["props_json"]),
                }
                for r in rows
            ]

    def search_pages(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        q = query.strip()[:120]
        if not q:
            return []
        cap = max(1, min(limit, 50))
        like = f"%{escape_like(q)}%"
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT page_key, source_id, display_name, portal_url
                FROM pages
                WHERE display_name LIKE ? ESCAPE '\\' OR page_key LIKE ? ESCAPE '\\'
                ORDER BY display_name
                LIMIT ?
                """,
                (like, like, cap),
            ).fetchall()
            return [dict(r) for r in rows]

    def search_all(self, query: str, limit: int = 30) -> list[dict[str, Any]]:
        cap = max(1, min(limit, 100))
        ent_cap = max(1, min(cap, 60))
        page_cap = max(1, min(cap - ent_cap, 40))
        out: list[dict[str, Any]] = []
        for ent in self.search_entities(query, limit=ent_cap):
            out.append(
                {
                    "kind": "entity",
                    "id": ent["id"],
                    "label": ent["label"],
                    "subtitle": ent["type"],
                    "page_key": ent.get("page_key"),
                }
            )
        for page in self.search_pages(query, limit=page_cap):
            out.append(
                {
                    "kind": "page",
                    "id": page["page_key"],
                    "label": page.get("display_name") or page["page_key"],
                    "subtitle": page.get("source_id"),
                    "portal_url": page.get("portal_url"),
                }
            )
        return out[:cap]

    def portal_path_index(self) -> dict[str, str]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT page_key, portal_url FROM pages WHERE portal_url IS NOT NULL"
            ).fetchall()
        index: dict[str, str] = {}

        def norm(u: str) -> str:
            u = u.split("#")[0].split("?")[0]
            u = u.removeprefix("https://aps.autodesk.com").removeprefix("http://aps.autodesk.com")
            return u.rstrip("/").lower()

        for row in rows:
            index[norm(row["portal_url"])] = row["page_key"]
        return index

    def update_run_progress(
        self,
        run_id: int,
        *,
        pages_done: int,
        pages_total: int,
        message: str = "",
        cancelled: bool = False,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO run_progress (run_id, pages_done, pages_total, message, cancelled, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    pages_done=excluded.pages_done,
                    pages_total=excluded.pages_total,
                    message=excluded.message,
                    cancelled=excluded.cancelled,
                    updated_at=excluded.updated_at
                """,
                (run_id, pages_done, pages_total, message, int(cancelled), utc_now_iso()),
            )

    def is_run_cancelled(self, run_id: int) -> bool:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT cancelled FROM run_progress WHERE run_id = ?",
                (run_id,),
            ).fetchone()
            return bool(row and row["cancelled"])

    def request_run_cancel(self, run_id: int) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO run_progress (run_id, pages_done, pages_total, message, cancelled, updated_at)
                VALUES (?, 0, 0, 'cancel requested', 1, ?)
                ON CONFLICT(run_id) DO UPDATE SET cancelled = 1, updated_at = excluded.updated_at
                """,
                (run_id, utc_now_iso()),
            )

    def get_app_state(self, key: str) -> Any | None:
        with self.connect() as conn:
            row = conn.execute("SELECT value_json FROM app_state WHERE key = ?", (key,)).fetchone()
            if not row:
                return None
            return json.loads(row["value_json"])

    def set_app_state(self, key: str, value: Any) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO app_state (key, value_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
                """,
                (key, json.dumps(value), utc_now_iso()),
            )

    def delete_app_state(self, key: str) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM app_state WHERE key = ?", (key,))

    def get_ui_pref(self, key: str) -> Any | None:
        with self.connect() as conn:
            row = conn.execute("SELECT value_json FROM ui_prefs WHERE key = ?", (key,)).fetchone()
            if not row:
                return None
            return json.loads(row["value_json"])

    def set_ui_pref(self, key: str, value: Any) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO ui_prefs (key, value_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
                """,
                (key, json.dumps(value), utc_now_iso()),
            )

    def create_job(self, kind: str, params: dict[str, Any]) -> int:
        now = utc_now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO jobs (kind, status, params_json, progress_json, created_at)
                VALUES (?, 'queued', ?, '{}', ?)
                """,
                (kind, json.dumps(params), now),
            )
            return int(cur.lastrowid)

    def update_job(
        self,
        job_id: int,
        *,
        status: str | None = None,
        progress: dict[str, Any] | None = None,
        message: str | None = None,
        run_id: int | None = None,
        cancelled: bool | None = None,
        started_at: str | None = None,
        finished_at: str | None = None,
        phase_key: str | None = None,
        phase_index: int | None = None,
        phase_count: int | None = None,
        error_json: dict[str, Any] | None = None,
        result_json: dict[str, Any] | None = None,
    ) -> None:
        sets: list[str] = []
        params: list[Any] = []
        if status is not None:
            sets.append("status = ?")
            params.append(status)
        if progress is not None:
            sets.append("progress_json = ?")
            params.append(json.dumps(progress))
        if message is not None:
            sets.append("message = ?")
            params.append(message)
        if run_id is not None:
            sets.append("run_id = ?")
            params.append(run_id)
        if cancelled is not None:
            sets.append("cancelled = ?")
            params.append(int(cancelled))
        if started_at is not None:
            sets.append("started_at = ?")
            params.append(started_at)
        if finished_at is not None:
            sets.append("finished_at = ?")
            params.append(finished_at)
        if phase_key is not None:
            sets.append("phase_key = ?")
            params.append(phase_key)
        if phase_index is not None:
            sets.append("phase_index = ?")
            params.append(phase_index)
        if phase_count is not None:
            sets.append("phase_count = ?")
            params.append(phase_count)
        if error_json is not None:
            sets.append("error_json = ?")
            params.append(json.dumps(error_json))
        if result_json is not None:
            sets.append("result_json = ?")
            params.append(json.dumps(result_json))
        if not sets:
            return
        params.append(job_id)
        with self.connect() as conn:
            conn.execute(f"UPDATE jobs SET {', '.join(sets)} WHERE id = ?", params)

    def append_job_log(self, job_id: int, level: str, message: str) -> int:
        now = utc_now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                "INSERT INTO job_logs (job_id, ts, level, message) VALUES (?, ?, ?, ?)",
                (job_id, now, level, message[:2000]),
            )
            log_id = int(cur.lastrowid)
            conn.execute(
                """
                DELETE FROM job_logs WHERE job_id = ? AND id NOT IN (
                    SELECT id FROM job_logs WHERE job_id = ? ORDER BY id DESC LIMIT 5000
                )
                """,
                (job_id, job_id),
            )
            conn.execute(
                "DELETE FROM job_logs WHERE ts < datetime('now', '-14 days')",
            )
            return log_id

    def list_job_logs(
        self, job_id: int, after_id: int = 0, limit: int = 200
    ) -> list[dict[str, Any]]:
        cap = max(1, min(limit, 500))
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, job_id, ts, level, message FROM job_logs
                WHERE job_id = ? AND id > ? ORDER BY id ASC LIMIT ?
                """,
                (job_id, after_id, cap),
            ).fetchall()
            return [dict(r) for r in rows]

    def get_job(self, job_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if not row:
                return None
            return self._hydrate_job_row(row)

    def list_jobs(self, limit: int = 50, status: str | None = None) -> list[dict[str, Any]]:
        cap = max(1, min(limit, 100))
        with self.connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM jobs WHERE status = ? ORDER BY id DESC LIMIT ?",
                    (status, cap),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM jobs ORDER BY id DESC LIMIT ?",
                    (cap,),
                ).fetchall()
            return [self._hydrate_job_row(row) for row in rows]

    def is_job_cancelled(self, job_id: int) -> bool:
        with self.connect() as conn:
            row = conn.execute("SELECT cancelled FROM jobs WHERE id = ?", (job_id,)).fetchone()
            return bool(row and row["cancelled"])

    def request_job_cancel(self, job_id: int) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE jobs SET cancelled = 1, message = 'cancel requested' WHERE id = ?",
                (job_id,),
            )

    def running_job(self) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM jobs WHERE status = 'running' ORDER BY id ASC LIMIT 1"
            ).fetchone()
            return self._hydrate_job_row(row) if row else None

    def next_queued_job(self) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM jobs WHERE status = 'queued' ORDER BY id ASC LIMIT 1"
            ).fetchone()
            return self._hydrate_job_row(row) if row else None

    def active_sync_job_for(self, source_id: str) -> dict[str, Any] | None:
        """A queued or running sync job that covers ``source_id`` (named, or a run of everything)."""
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM jobs WHERE kind = 'sync' AND status IN ('queued', 'running') "
                "ORDER BY id"
            ).fetchall()
        for row in rows:
            job = self._hydrate_job_row(row)
            named = job["params"].get("sources") or []
            if not named or source_id in named:
                return job
        return None

    def queued_job_count(self) -> int:
        with self.connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS n FROM jobs WHERE status = 'queued'").fetchone()
            return int(row["n"]) if row else 0

    def active_job(self) -> dict[str, Any] | None:
        running = self.running_job()
        if running is not None:
            return running
        return self.next_queued_job()

    def replace_doc_relations(
        self, from_doc_id: str, rows: list[tuple[str, str, str, str]]
    ) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute("DELETE FROM doc_relations WHERE from_doc_id = ?", (from_doc_id,))
            for from_id, rel_type, to_ref, label in rows:
                conn.execute(
                    """
                    INSERT INTO doc_relations (from_doc_id, rel_type, to_ref, label, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(from_doc_id, rel_type, to_ref) DO UPDATE SET
                      label = excluded.label, created_at = excluded.created_at
                    """,
                    (from_id, rel_type, to_ref, label, now),
                )

    @staticmethod
    def _resolve_registry_page_id(
        conn: sqlite3.Connection, page_id: str, page_key: str
    ) -> tuple[str, sqlite3.Row | None]:
        """Canonical page_id for version history; page_key wins over page_id."""
        by_key = conn.execute(
            "SELECT page_id, current_version_id FROM page_registry WHERE page_key = ?",
            (page_key,),
        ).fetchone()
        if by_key:
            return str(by_key["page_id"]), by_key
        by_id = conn.execute(
            "SELECT page_id, current_version_id FROM page_registry WHERE page_id = ?",
            (page_id,),
        ).fetchone()
        if by_id:
            return str(by_id["page_id"]), by_id
        return page_id, None

    def _touch_page_registry(
        self,
        conn: sqlite3.Connection,
        *,
        page_id: str,
        page_key: str,
        source_id: str,
        note_path: str | None,
        kind: str,
        run_id: int,
        now: str,
        version_id: int | None = None,
        changed: bool,
    ) -> str:
        """Insert or update page_registry; return canonical page_id."""
        page_id, _ = self._resolve_registry_page_id(conn, page_id, page_key)
        existing_key = conn.execute(
            "SELECT page_id FROM page_registry WHERE page_key = ?",
            (page_key,),
        ).fetchone()
        if existing_key:
            page_id = str(existing_key["page_id"])
            if changed and version_id is not None:
                conn.execute(
                    """
                    UPDATE page_registry SET
                        note_path = COALESCE(?, note_path), kind = ?,
                        current_version_id = ?, last_seen_run = ?, last_changed_run = ?, updated_at = ?
                    WHERE page_key = ?
                    """,
                    (note_path, kind, version_id, run_id, run_id, now, page_key),
                )
            else:
                conn.execute(
                    """
                    UPDATE page_registry SET
                        last_seen_run = ?, updated_at = ?, note_path = COALESCE(?, note_path)
                    WHERE page_key = ?
                    """,
                    (run_id, now, note_path, page_key),
                )
            return page_id

        existing_id = conn.execute(
            "SELECT page_key FROM page_registry WHERE page_id = ?",
            (page_id,),
        ).fetchone()
        if existing_id:
            if changed and version_id is not None:
                conn.execute(
                    """
                    UPDATE page_registry SET
                        page_key = ?, note_path = COALESCE(?, note_path), kind = ?,
                        current_version_id = ?, last_seen_run = ?, last_changed_run = ?, updated_at = ?
                    WHERE page_id = ?
                    """,
                    (page_key, note_path, kind, version_id, run_id, run_id, now, page_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE page_registry SET
                        page_key = ?, last_seen_run = ?, updated_at = ?, note_path = COALESCE(?, note_path)
                    WHERE page_id = ?
                    """,
                    (page_key, run_id, now, note_path, page_id),
                )
            return page_id
        try:
            conn.execute(
                """
                INSERT INTO page_registry (
                    page_id, page_key, source_id, note_path, kind, status,
                    current_version_id, first_seen_run, last_seen_run, last_changed_run, updated_at
                ) VALUES (?, ?, ?, ?, ?, 'active', ?, ?, ?, ?, ?)
                """,
                (
                    page_id,
                    page_key,
                    source_id,
                    note_path,
                    kind,
                    version_id,
                    run_id,
                    run_id,
                    run_id if changed else run_id,
                    now,
                ),
            )
        except sqlite3.IntegrityError:
            row = conn.execute(
                "SELECT page_id FROM page_registry WHERE page_key = ?",
                (page_key,),
            ).fetchone()
            if not row:
                raise
            page_id = str(row["page_id"])
            if changed and version_id is not None:
                conn.execute(
                    """
                    UPDATE page_registry SET
                        note_path = COALESCE(?, note_path), kind = ?,
                        current_version_id = ?, last_seen_run = ?, last_changed_run = ?, updated_at = ?
                    WHERE page_key = ?
                    """,
                    (note_path, kind, version_id, run_id, run_id, now, page_key),
                )
            else:
                conn.execute(
                    """
                    UPDATE page_registry SET last_seen_run = ?, updated_at = ?, note_path = COALESCE(?, note_path)
                    WHERE page_key = ?
                    """,
                    (run_id, now, note_path, page_key),
                )
        return page_id

    def record_page_version(
        self,
        *,
        page_id: str,
        page_key: str,
        source_id: str,
        content_hash: str,
        parser_version: str,
        model_json: dict[str, Any],
        normalized_hash: str,
        run_id: int,
        markdown: str,
        render_version: str,
        note_path: str | None,
        kind: str,
    ) -> int | None:
        now = utc_now_iso()
        with self.connect() as conn:
            page_id, reg = self._resolve_registry_page_id(conn, page_id, page_key)
            current_norm: str | None = None
            if reg and reg["current_version_id"]:
                row = conn.execute(
                    "SELECT normalized_hash FROM page_versions WHERE id = ?",
                    (reg["current_version_id"],),
                ).fetchone()
                if row:
                    current_norm = row["normalized_hash"]

            if current_norm == normalized_hash:
                self._refresh_enrichment(conn, reg, model_json)
                page_id = self._touch_page_registry(
                    conn,
                    page_id=page_id,
                    page_key=page_key,
                    source_id=source_id,
                    note_path=note_path,
                    kind=kind,
                    run_id=run_id,
                    now=now,
                    version_id=None,
                    changed=False,
                )
                conn.execute("UPDATE pages SET page_id = ? WHERE page_key = ?", (page_id, page_key))
                return None

            conn.execute(
                """
                INSERT OR IGNORE INTO documents (
                    content_hash, parser_version, model_json, normalized_hash, created_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (content_hash, parser_version, json.dumps(model_json), normalized_hash, now),
            )

            ver_row = conn.execute(
                "SELECT COALESCE(MAX(version_no), 0) AS n FROM page_versions WHERE page_id = ?",
                (page_id,),
            ).fetchone()
            version_no = int(ver_row["n"]) + 1
            cur = conn.execute(
                """
                INSERT INTO page_versions (
                    page_id, version_no, content_hash, normalized_hash, run_id,
                    created_at, markdown, render_version
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    page_id,
                    version_no,
                    content_hash,
                    normalized_hash,
                    run_id,
                    now,
                    markdown,
                    render_version,
                ),
            )
            version_id = int(cur.lastrowid)
            conn.execute(
                "UPDATE changes SET after_version_id = ? "
                "WHERE run_id = ? AND page_key = ? AND after_version_id IS NULL",
                (version_id, run_id, page_key),
            )

            page_id = self._touch_page_registry(
                conn,
                page_id=page_id,
                page_key=page_key,
                source_id=source_id,
                note_path=note_path,
                kind=kind,
                run_id=run_id,
                now=now,
                version_id=version_id,
                changed=True,
            )

            conn.execute("UPDATE pages SET page_id = ? WHERE page_key = ?", (page_id, page_key))
            return version_id

    @staticmethod
    def _refresh_enrichment(
        conn: sqlite3.Connection, reg: sqlite3.Row | None, model_json: dict[str, Any]
    ) -> None:
        """Store the export-only fields (server URLs, parameter locations, request example) on a
        page that has not otherwise changed. They are in no hash, so a page stored before they
        existed would never get them. Only a difference in those fields alone is written."""
        if not reg or not reg["current_version_id"]:
            return
        row = conn.execute(
            "SELECT d.content_hash, d.model_json FROM page_versions v "
            "JOIN documents d ON d.content_hash = v.content_hash WHERE v.id = ?",
            (reg["current_version_id"],),
        ).fetchone()
        if not row or not row["model_json"]:
            return
        from apiripple.parse.models import strip_enrichment

        old = json.loads(row["model_json"])
        if old != model_json and strip_enrichment(old) == strip_enrichment(model_json):
            conn.execute(
                "UPDATE documents SET model_json = ? WHERE content_hash = ?",
                (json.dumps(model_json), row["content_hash"]),
            )

    def get_document_model_json(self, content_hash: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT model_json FROM documents WHERE content_hash = ?",
                (content_hash,),
            ).fetchone()
        if not row or not row["model_json"]:
            return None
        return json.loads(row["model_json"])

    def get_page_version(
        self, page_id: str, version_no: int | None = None
    ) -> dict[str, Any] | None:
        with self.connect() as conn:
            if version_no is None:
                reg = conn.execute(
                    "SELECT current_version_id FROM page_registry WHERE page_id = ?",
                    (page_id,),
                ).fetchone()
                if not reg or not reg["current_version_id"]:
                    return None
                row = conn.execute(
                    "SELECT * FROM page_versions WHERE id = ?",
                    (reg["current_version_id"],),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM page_versions WHERE page_id = ? AND version_no = ?",
                    (page_id, version_no),
                ).fetchone()
            return dict(row) if row else None

    def current_document(
        self, *, page_id: str | None = None, page_key: str | None = None
    ) -> dict[str, Any] | None:
        """Parsed model of the page's current version (registry → version → document)."""
        if page_id is None and page_key is None:
            return None
        column = "r.page_id" if page_id is not None else "r.page_key"
        with self.connect() as conn:
            row = conn.execute(
                f"""
                SELECT d.model_json FROM page_registry r
                JOIN page_versions v ON v.id = r.current_version_id
                JOIN documents d ON d.content_hash = v.content_hash
                WHERE {column} = ?
                """,
                (page_id if page_id is not None else page_key,),
            ).fetchone()
        if not row or not row["model_json"]:
            return None
        return json.loads(row["model_json"])

    def list_current_documents(self) -> list[tuple[str, dict[str, Any]]]:
        """``(page_key, model)`` for every page that has a current version."""
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT r.page_key, d.model_json FROM page_registry r
                JOIN page_versions v ON v.id = r.current_version_id
                JOIN documents d ON d.content_hash = v.content_hash
                WHERE d.model_json IS NOT NULL
                ORDER BY r.page_key
                """
            ).fetchall()
        return [(r["page_key"], json.loads(r["model_json"])) for r in rows]

    def pages_missing_document(self) -> list[str]:
        """Page keys with a legacy snapshot but no current document under their key or ``page_id``.

        A stale row for an older CDN build shares its ``page_id`` with the live page, so it counts
        as covered when that page has a document. Anything else needs ``migrate v2``.
        """
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT p.page_key FROM pages p
                WHERE EXISTS (SELECT 1 FROM snapshots s WHERE s.page_key = p.page_key)
                  AND NOT EXISTS (
                    SELECT 1 FROM page_registry r
                    JOIN page_versions v ON v.id = r.current_version_id
                    JOIN documents d ON d.content_hash = v.content_hash
                    WHERE r.page_key = p.page_key OR (p.page_id IS NOT NULL AND r.page_id = p.page_id)
                  )
                ORDER BY p.page_key
                """
            ).fetchall()
        return [r["page_key"] for r in rows]

    def get_vault_manifest(self, note_path: str) -> dict[str, Any] | None:
        return self.get_vault_manifest_many([note_path]).get(note_path)

    def get_vault_manifest_many(self, note_paths: list[str]) -> dict[str, dict[str, Any]]:
        if not note_paths:
            return {}
        unique = list(dict.fromkeys(note_paths))
        placeholders = ",".join("?" * len(unique))
        with self.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT note_path, page_id, owner, generated_sha, written_at
                FROM vault_manifest
                WHERE note_path IN ({placeholders})
                """,
                unique,
            ).fetchall()
        return {str(row["note_path"]): dict(row) for row in rows}

    def get_vault_manifest_by_page_id(self, page_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT note_path, page_id, owner, generated_sha, written_at
                FROM vault_manifest WHERE page_id = ? ORDER BY written_at DESC LIMIT 1
                """,
                (page_id,),
            ).fetchone()
            return dict(row) if row else None

    def upsert_vault_manifest(
        self,
        note_path: str,
        *,
        page_id: str | None,
        owner: str,
        generated_sha: str | None,
    ) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO vault_manifest (note_path, page_id, owner, generated_sha, written_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(note_path) DO UPDATE SET
                    page_id = excluded.page_id,
                    owner = excluded.owner,
                    generated_sha = excluded.generated_sha,
                    written_at = excluded.written_at
                """,
                (note_path, page_id, owner, generated_sha, now),
            )

    def delete_vault_manifest(self, note_path: str) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM vault_manifest WHERE note_path = ?", (note_path,))

    def list_tool_manifest_rows(self, scope_source_ids: set[str] | None) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if scope_source_ids:
                placeholders = ",".join("?" for _ in scope_source_ids)
                rows = conn.execute(
                    f"""
                    SELECT m.note_path, m.page_id, m.owner, m.generated_sha, m.written_at
                    FROM vault_manifest m
                    INNER JOIN page_registry r ON r.page_id = m.page_id
                    WHERE m.owner = 'tool' AND r.source_id IN ({placeholders})
                    """,
                    tuple(scope_source_ids),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT note_path, page_id, owner, generated_sha, written_at FROM vault_manifest WHERE owner = 'tool'"
                ).fetchall()
            return [dict(r) for r in rows]

    def list_vault_conflicts(self, limit: int = 50) -> list[dict[str, Any]]:
        cap = max(1, min(limit, 200))
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, note_path, page_id, detected_at, saved_path, resolved
                FROM vault_conflicts
                WHERE resolved = 0
                ORDER BY id DESC
                LIMIT ?
                """,
                (cap,),
            ).fetchall()
        return [dict(r) for r in rows]

    def record_vault_conflict(
        self,
        note_path: str,
        *,
        page_id: str | None,
        saved_path: str,
    ) -> int:
        now = utc_now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO vault_conflicts (note_path, page_id, detected_at, saved_path, resolved)
                VALUES (?, ?, ?, ?, 0)
                """,
                (note_path, page_id, now, saved_path),
            )
            return int(cur.lastrowid)

    def update_page_registry_status(self, page_id: str, status: str) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                "UPDATE page_registry SET status = ?, updated_at = ? WHERE page_id = ?",
                (status, now, page_id),
            )

    def search_note_index(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        like = f"%{escape_like(query.strip())}%"
        cap = max(1, min(limit, 50))
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT note_path, title, kind
                FROM note_index
                WHERE title LIKE ? ESCAPE '\\' OR note_path LIKE ? ESCAPE '\\'
                ORDER BY title
                LIMIT ?
                """,
                (like, like, cap),
            ).fetchall()
            return [dict(r) for r in rows]

    def delete_note_index(self, note_path: str) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM note_index WHERE note_path = ?", (note_path,))
            conn.execute("DELETE FROM note_links WHERE src = ? OR dst = ?", (note_path, note_path))

    def upsert_note_index(
        self,
        note_path: str,
        *,
        title: str,
        kind: str,
        mtime: float,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO note_index (note_path, title, kind, mtime)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(note_path) DO UPDATE SET
                    title = excluded.title,
                    kind = excluded.kind,
                    mtime = excluded.mtime
                """,
                (note_path, title, kind, mtime),
            )

    def get_note_index_row(self, note_path: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT note_path, title, kind, mtime FROM note_index WHERE note_path = ?",
                (note_path,),
            ).fetchone()
            return dict(row) if row else None

    def list_backlink_sources(
        self, note_path: str, candidates: list[str], limit: int = 100
    ) -> list[str]:
        if not candidates:
            return []
        cap = max(1, min(limit, 500))
        placeholders = ",".join("?" * len(candidates))
        with self.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT DISTINCT src FROM note_links
                WHERE dst IN ({placeholders})
                ORDER BY src
                LIMIT ?
                """,
                [*candidates, cap],
            ).fetchall()
        return [str(r["src"]) for r in rows]

    def list_note_links(
        self, note_path: str, *, direction: str = "out", limit: int = 100
    ) -> list[str]:
        cap = max(1, min(limit, 500))
        with self.connect() as conn:
            if direction == "in":
                rows = conn.execute(
                    "SELECT src FROM note_links WHERE dst = ? ORDER BY src LIMIT ?",
                    (note_path, cap),
                ).fetchall()
                return [r["src"] for r in rows]
            rows = conn.execute(
                "SELECT dst FROM note_links WHERE src = ? ORDER BY dst LIMIT ?",
                (note_path, cap),
            ).fetchall()
            return [r["dst"] for r in rows]

    def list_link_edges(self, limit: int = 500) -> list[dict[str, str]]:
        cap = max(1, min(limit, 5000))
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT src, dst FROM note_links ORDER BY src, dst LIMIT ?",
                (cap,),
            ).fetchall()
        return [{"src": r["src"], "dst": r["dst"]} for r in rows]

    def replace_note_links(self, src: str, destinations: list[str]) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM note_links WHERE src = ?", (src,))
            for dst in destinations:
                conn.execute(
                    "INSERT OR IGNORE INTO note_links (src, dst) VALUES (?, ?)",
                    (src, dst),
                )

    def upsert_note_fts(self, note_path: str, title: str, body: str) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM note_fts WHERE note_path = ?", (note_path,))
            conn.execute(
                "INSERT INTO note_fts (note_path, title, body) VALUES (?, ?, ?)",
                (note_path, title, body),
            )

    def insert_notify_event(self, event_id: str, event_type: str, payload: dict[str, Any]) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO notify_events (id, event_type, payload_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (event_id, event_type, json.dumps(payload), utc_now_iso()),
            )

    def find_notify_event_by_dedupe(self, dedupe_key: str, event_type: str) -> str | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT id FROM notify_events
                WHERE event_type = ? AND json_extract(payload_json, '$._dedupe') = ?
                ORDER BY created_at DESC LIMIT 1
                """,
                (event_type, dedupe_key),
            ).fetchone()
        return str(row["id"]) if row else None

    def list_notification_rules(
        self,
        *,
        enabled_only: bool = True,
        event_type: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses = ["1=1"]
        params: list[Any] = []
        if enabled_only:
            clauses.append("enabled = 1")
        if event_type:
            clauses.append("event_type = ?")
            params.append(event_type)
        where = " AND ".join(clauses)
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM notification_rules WHERE {where} ORDER BY id",
                params,
            ).fetchall()
        return [dict(r) for r in rows]

    def create_notification_rule(
        self,
        event_type: str,
        channel: str,
        config: dict[str, Any],
        *,
        enabled: bool = True,
        watchlist_id: int | None = None,
    ) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO notification_rules
                    (event_type, channel, config_json, enabled, created_at, watchlist_id)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    event_type,
                    channel,
                    json.dumps(config),
                    1 if enabled else 0,
                    utc_now_iso(),
                    watchlist_id,
                ),
            )
            return int(cur.lastrowid)

    def insert_notification_delivery(
        self,
        *,
        event_id: str,
        rule_id: int | None,
        channel: str,
        status: str,
        detail: dict[str, Any],
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO notification_deliveries
                (event_id, rule_id, channel, status, detail_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    event_id,
                    rule_id,
                    channel,
                    status,
                    json.dumps(detail),
                    utc_now_iso(),
                ),
            )

    def list_notify_events(self, *, limit: int = 50) -> list[dict[str, Any]]:
        cap = max(1, min(limit, 200))
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM notify_events ORDER BY created_at DESC LIMIT ?",
                (cap,),
            ).fetchall()
        out: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            item["payload"] = json.loads(item.pop("payload_json") or "{}")
            out.append(item)
        return out

    def list_watchlist(self, *, kind: str | None = None) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if kind:
                rows = conn.execute(
                    "SELECT * FROM watchlist_items WHERE kind = ? ORDER BY id",
                    (kind,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM watchlist_items ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    def add_watchlist_item(self, kind: str, value: str, label: str | None = None) -> int:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO watchlist_items (kind, value, label, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (kind, value, label, utc_now_iso()),
            )
            row = conn.execute(
                "SELECT id FROM watchlist_items WHERE kind = ? AND value = ?",
                (kind, value),
            ).fetchone()
            return int(row["id"]) if row else 0

    def remove_watchlist_item(self, item_id: int) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM watchlist_items WHERE id = ?", (item_id,))

    def get_source_probe_state(self, source_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM source_probe_state WHERE source_id = ?",
                (source_id,),
            ).fetchone()
        return dict(row) if row else None

    def upsert_source_probe_state(
        self,
        source_id: str,
        page_count: int,
        detail: dict[str, Any],
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO source_probe_state (source_id, page_count, checked_at, detail_json)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(source_id) DO UPDATE SET
                    page_count = excluded.page_count,
                    checked_at = excluded.checked_at,
                    detail_json = excluded.detail_json
                """,
                (source_id, page_count, utc_now_iso(), json.dumps(detail)),
            )

    def insert_changelog_entries(self, entries: list[dict[str, Any]]) -> int:
        n = 0
        with self.connect() as conn:
            for entry in entries:
                conn.execute(
                    """
                    INSERT INTO changelog_entries
                    (source, title, url, published_at, summary, payload_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        entry.get("source", "feed"),
                        entry.get("title", ""),
                        entry.get("url"),
                        entry.get("published_at"),
                        entry.get("summary"),
                        json.dumps(entry.get("payload") or {}),
                        utc_now_iso(),
                    ),
                )
                n += 1
        return n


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
