"""v6 PR4: extract deprecation and sunset dates from change text."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import Any

from apiripple.store.db import Store

_DATE_ISO = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
_DATE_TEXT = re.compile(
    r"\b(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|"
    r"October|November|December)\s+(20\d{2})\b",
    re.I,
)
_DEADLINE_HINT = re.compile(
    r"(?i)\b(deprecated|deprecation|sunset|sunsets|removed on|will be removed|"
    r"end of life|\beol\b|retired on|no longer supported)\b"
)
_MONTHS = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}


def message_has_deadline(text: str) -> bool:
    if not text or not _DEADLINE_HINT.search(text):
        return False
    return bool(_DATE_ISO.search(text) or _DATE_TEXT.search(text))


def _parse_date(text: str) -> str | None:
    m = _DATE_ISO.search(text)
    if m:
        return m.group(1)
    m = _DATE_TEXT.search(text)
    if not m:
        return None
    day, month, year = int(m.group(1)), _MONTHS[m.group(2).lower()], int(m.group(3))
    try:
        return datetime(year, month, day, tzinfo=UTC).date().isoformat()
    except ValueError:
        return None


def extract_from_text(text: str, *, source: str = "") -> list[dict[str, Any]]:
    if not text or not _DEADLINE_HINT.search(text):
        return []
    when = _parse_date(text)
    if not when:
        return []
    excerpt = text.strip().replace("\n", " ")[:240]
    return [
        {
            "date": when,
            "kind": "deadline",
            "summary": excerpt,
            "source": source,
        }
    ]


def extract_from_change_row(row: dict[str, Any]) -> list[dict[str, Any]]:
    detail = row.get("detail")
    if isinstance(detail, str):
        try:
            detail = json.loads(detail)
        except json.JSONDecodeError:
            detail = {}
    if not isinstance(detail, dict):
        detail = {}
    msg = str(detail.get("message") or "")
    hits = extract_from_text(msg, source="change")
    out: list[dict[str, Any]] = []
    for hit in hits:
        out.append(
            {
                **hit,
                "change_id": int(row["id"]),
                "page_key": row.get("page_key"),
                "display_name": row.get("display_name"),
                "portal_url": row.get("portal_url"),
                "run_id": row.get("run_id"),
            }
        )
    return out


def list_deadlines(
    store: Store,
    *,
    since_iso: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    cap = max(1, min(limit, 500))
    clauses = ["c.is_baseline = 0"]
    params: list[Any] = []
    if since_iso:
        clauses.append("r.started_at >= ?")
        params.append(since_iso)
    where = " AND ".join(clauses)
    with store.connect() as conn:
        rows = conn.execute(
            f"""
            SELECT c.id, c.run_id, c.page_key, c.detail_json, c.source_id,
                   p.display_name, p.portal_url
            FROM changes c
            JOIN runs r ON r.id = c.run_id
            LEFT JOIN pages p ON p.page_key = c.page_key
            WHERE {where}
            ORDER BY c.id DESC
            LIMIT ?
            """,
            (*params, cap * 4),
        ).fetchall()
    found: list[dict[str, Any]] = []
    seen: set[tuple[int, str]] = set()
    for row in rows:
        item = dict(row)
        item["detail"] = json.loads(item.pop("detail_json") or "{}")
        for hit in extract_from_change_row(item):
            key = (int(hit["change_id"]), str(hit["date"]))
            if key in seen:
                continue
            seen.add(key)
            found.append(hit)
        if len(found) >= cap:
            break
    found.sort(key=lambda h: (h["date"], -int(h["change_id"])))
    return found[:cap]


def render_ics(deadlines: list[dict[str, Any]]) -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//APIRipple//Deadlines//EN",
        "CALSCALE:GREGORIAN",
    ]
    for idx, item in enumerate(deadlines):
        day = str(item["date"]).replace("-", "")
        uid = f"deadline-{item.get('change_id', idx)}-{day}@apiripple"
        summary = str(item.get("display_name") or "API deadline").replace("\n", " ")
        desc = str(item.get("summary") or "").replace("\n", "\\n")
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{uid}",
                f"DTSTAMP:{stamp}",
                f"DTSTART;VALUE=DATE:{day}",
                f"SUMMARY:{summary[:120]}",
                f"DESCRIPTION:{desc[:500]}",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
