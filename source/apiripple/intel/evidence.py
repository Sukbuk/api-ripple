"""v6 P0.3: passage-level evidence from stored page versions."""

from __future__ import annotations

import json
import re
from typing import Any

from apiripple.diff.engine import _PROSE_HEADING_RE, _normalize_sample_content  # prose section keys
from apiripple.diff.text import unified_markdown_diff
from apiripple.store.db import Store

_PROSE_HEADING_RE_IMPORT = _PROSE_HEADING_RE

# Rows matching this belong in History (/api/changes), not the Today feed (v6 P0.3).
_FEED_EVIDENCE_SQL = """(
    (c.before_version_id IS NOT NULL AND c.after_version_id IS NOT NULL)
    OR (
        json_extract(c.detail_json, '$.before') IS NOT NULL
        AND json_extract(c.detail_json, '$.after') IS NOT NULL
        AND json_extract(c.detail_json, '$.before') != json_extract(c.detail_json, '$.after')
    )
)"""


def feed_evidence_sql() -> str:
    return _FEED_EVIDENCE_SQL


def row_has_feed_evidence(row: dict) -> bool:
    if row.get("before_version_id") and row.get("after_version_id"):
        return True
    detail = row.get("detail")
    if not isinstance(detail, dict):
        return False
    before, after = detail.get("before"), detail.get("after")
    return before is not None and after is not None and before != after


def _prose_sections(md: str) -> dict[str, str]:
    blocks: dict[str, str] = {}
    current = "#root"
    buf: list[str] = []
    for line in (md or "").splitlines():
        m = _PROSE_HEADING_RE.match(line)
        if m:
            if buf:
                blocks[current] = "\n".join(buf).strip()
            slug = re.sub(r"[^\w]+", "-", m.group(2).strip().lower()).strip("-") or "section"
            current = f"#{slug}"
            buf = [line]
        else:
            buf.append(line)
    if buf:
        blocks[current] = "\n".join(buf).strip()
    return blocks


def _model_from_version(store: Store, version_row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not version_row:
        return None
    return store.get_document_model_json(version_row["content_hash"])


def _extract_field(model: dict[str, Any] | None, field_path: str) -> str:
    if not model or not field_path:
        return ""
    if field_path.startswith("#") or field_path == "#root":
        sections = _prose_sections(str(model.get("prose_markdown") or ""))
        return sections.get(field_path, "")
    parts = field_path.split(".")
    cur: Any = model
    for part in parts:
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError):
                return ""
        else:
            return ""
    if cur is None:
        return ""
    return str(cur)


def _sdk_member_text(model: dict[str, Any] | None, entity_ref: str) -> tuple[str, str]:
    if not model or not entity_ref:
        return "", ""
    members = model.get("sdk_members") or []
    for m in members:
        if str(m.get("name") or "") == entity_ref:
            return json.dumps(m, sort_keys=True), ""
    return "", ""


def passage_texts(
    store: Store,
    *,
    before_version_id: int | None,
    after_version_id: int | None,
    field_path: str,
    entity_ref: str,
    detail: dict[str, Any],
) -> tuple[str, str]:
    """Return before and after passage text for one change."""
    b_raw = detail.get("before")
    a_raw = detail.get("after")
    if b_raw is not None and a_raw is not None:
        b_text, a_text = str(b_raw), str(a_raw)
        if _normalize_sample_content(b_text) != _normalize_sample_content(a_text):
            return b_text, a_text

    with store.connect() as conn:
        before_row = None
        after_row = None
        if before_version_id:
            before_row = conn.execute(
                "SELECT * FROM page_versions WHERE id = ?", (before_version_id,)
            ).fetchone()
        if after_version_id:
            after_row = conn.execute(
                "SELECT * FROM page_versions WHERE id = ?", (after_version_id,)
            ).fetchone()
    before_model = _model_from_version(store, dict(before_row) if before_row else None)
    after_model = _model_from_version(store, dict(after_row) if after_row else None)

    if entity_ref:
        b, _ = _sdk_member_text(before_model, entity_ref)
        a, _ = _sdk_member_text(after_model, entity_ref)
        if b or a:
            return b, a

    path = field_path or str(detail.get("path") or "")
    if path:
        return _extract_field(before_model, path), _extract_field(after_model, path)

    if before_row and after_row:
        return str(before_row["markdown"] or ""), str(after_row["markdown"] or "")
    return "", ""


def build_evidence(store: Store, change_id: int) -> dict[str, Any] | None:
    with store.connect() as conn:
        row = conn.execute("SELECT * FROM changes WHERE id = ?", (change_id,)).fetchone()
    if not row:
        return None
    change = dict(row)
    detail = json.loads(change.get("detail_json") or "{}")
    before_id = change.get("before_version_id")
    after_id = change.get("after_version_id")
    if not before_id or not after_id:
        return {
            "change_id": change_id,
            "evidence_available": False,
            "before_text": "",
            "after_text": "",
            "unified_diff": "",
            "mode": "unavailable",
        }

    before_text, after_text = passage_texts(
        store,
        before_version_id=before_id,
        after_version_id=after_id,
        field_path=str(change.get("field_path") or ""),
        entity_ref=str(change.get("entity_ref") or ""),
        detail=detail,
    )
    if _normalize_sample_content(before_text) == _normalize_sample_content(after_text):
        before_text, after_text = "", ""
        unified = ""
        mode = "empty"
    else:
        unified = unified_markdown_diff(before_text, after_text, "before", "after")
        mode = "passage"

    page_id = None
    with store.connect() as conn:
        pg = conn.execute(
            "SELECT page_id FROM pages WHERE page_key = ?", (change["page_key"],)
        ).fetchone()
        if pg:
            page_id = pg["page_id"]

    return {
        "change_id": change_id,
        "page_id": page_id,
        "evidence_available": True,
        "before_text": before_text,
        "after_text": after_text,
        "unified_diff": unified,
        "mode": mode,
    }
