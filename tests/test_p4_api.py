from __future__ import annotations

from apiripple.store.db import Store, escape_fts_query, escape_like


def test_escape_fts_strips_operators() -> None:
    assert escape_fts_query('foo:"bar"') == '"foo" "bar"'
    assert escape_fts_query("") == ""


def test_escape_like() -> None:
    assert escape_like("100%") == "100\\%"


def test_list_changes_pagination(tmp_path) -> None:
    db = tmp_path / "t.db"
    store = Store(db)
    store.init_schema()
    with store.connect() as conn:
        conn.execute(
            "INSERT INTO runs (id, started_at, finished_at, status) VALUES (1, '2026-01-01T00:00:00+00:00', NULL, 'completed')"  # noqa: E501
        )
        conn.execute(
            """
            INSERT INTO pages
              (page_key, source_id, cdn_source, portal_url, display_name, first_seen, last_changed)
            VALUES ('pk1', 'acc', 'x', '', 'Page One', '2026-01-01', '2026-01-01')
            """
        )
        conn.execute(
            "INSERT INTO changes (id, run_id, page_key, change_type, detail_json) VALUES (1, 1, 'pk1', 'modified', '{}')"  # noqa: E501
        )
    page = store.list_changes(limit=10, offset=0)
    assert page["total"] == 1
    assert page["items"][0]["display_name"] == "Page One"
    assert page["items"][0]["run_started_at"] is not None
