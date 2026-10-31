from __future__ import annotations

from pathlib import Path

from apiripple.store.db import Store


def _file_size(path: Path) -> int:
    return path.stat().st_size if path.is_file() else 0


def compact_database(store: Store, *, drop_snapshots: bool = True) -> dict[str, int | bool]:
    """
    Drop legacy snapshot rows when documents exist, then VACUUM (PIPE-9).
    """
    db_path = store.db_path
    before = _file_size(db_path)
    dropped_snapshots = False
    doc_count = 0
    with store.connect() as conn:
        doc_count = int(conn.execute("SELECT COUNT(*) AS n FROM documents").fetchone()["n"])
        snap_count = int(conn.execute("SELECT COUNT(*) AS n FROM snapshots").fetchone()["n"])
        if drop_snapshots and doc_count > 0 and snap_count > 0:
            conn.execute("DELETE FROM snapshots")
            dropped_snapshots = True
    import sqlite3

    conn = sqlite3.connect(store.db_path)
    try:
        conn.isolation_level = None
        conn.execute("VACUUM")
    finally:
        conn.close()
    after = _file_size(db_path)
    return {
        "bytes_before": before,
        "bytes_after": after,
        "documents": doc_count,
        "snapshots_dropped": dropped_snapshots,
    }
