from __future__ import annotations

from pathlib import Path

from apiripple.store.db import Store


def test_migration_005_creates_doc_relations(tmp_path: Path) -> None:
    store = Store(tmp_path / "state.db")
    store.init_schema()
    with store.connect() as conn:
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='doc_relations'"
        ).fetchone()
    assert row is not None
