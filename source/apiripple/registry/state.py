"""Per-source run state: last run, last publish and the healthy-discovery counter."""

from __future__ import annotations

from typing import Any

from apiripple.store.db import Store, utc_now_iso


class SourceStateRepo:
    def __init__(self, store: Store) -> None:
        self.store = store

    def get(self, source_id: str) -> dict[str, Any]:
        with self.store.connect() as conn:
            row = conn.execute(
                "SELECT * FROM source_state WHERE source_id = ?", (source_id,)
            ).fetchone()
        if row:
            return dict(row)
        return {
            "source_id": source_id,
            "last_run_id": None,
            "last_success_at": None,
            "last_publish_at": None,
            "consecutive_healthy_discoveries": 0,
        }

    def _ensure(self, conn: Any, source_id: str) -> None:
        conn.execute("INSERT OR IGNORE INTO source_state (source_id) VALUES (?)", (source_id,))

    def record_run(self, source_id: str, run_id: int) -> None:
        with self.store.connect() as conn:
            self._ensure(conn, source_id)
            conn.execute(
                "UPDATE source_state SET last_run_id = ? WHERE source_id = ?", (run_id, source_id)
            )

    def record_discovery(self, source_id: str, *, healthy: bool) -> int:
        """A healthy discovery counts up; anything else resets the count to zero."""
        with self.store.connect() as conn:
            self._ensure(conn, source_id)
            if healthy:
                conn.execute(
                    "UPDATE source_state SET consecutive_healthy_discoveries = "
                    "consecutive_healthy_discoveries + 1 WHERE source_id = ?",
                    (source_id,),
                )
            else:
                conn.execute(
                    "UPDATE source_state SET consecutive_healthy_discoveries = 0 "
                    "WHERE source_id = ?",
                    (source_id,),
                )
            row = conn.execute(
                "SELECT consecutive_healthy_discoveries FROM source_state WHERE source_id = ?",
                (source_id,),
            ).fetchone()
        return int(row[0])

    def record_outcome(self, source_id: str, *, success: bool, published: bool) -> None:
        now = utc_now_iso()
        with self.store.connect() as conn:
            self._ensure(conn, source_id)
            if success:
                conn.execute(
                    "UPDATE source_state SET last_success_at = ? WHERE source_id = ?",
                    (now, source_id),
                )
            if published:
                conn.execute(
                    "UPDATE source_state SET last_publish_at = ? WHERE source_id = ?",
                    (now, source_id),
                )
