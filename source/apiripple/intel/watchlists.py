"""Watchlists: saved rules that say which changes matter to someone (33 section 5).

Matching is deterministic and runs in SQL over indexed columns. A watchlist never affects
fetching, history or counts: deleting one deletes only the watchlist.

Selectors (domains, sources, page_keys, tags) say *where*; they are OR'd together. Filters
(path_prefixes, methods, scopes, risks, ops) narrow the result; each is OR'd inside and the
filters are AND'd with each other and with the selectors. A watchlist with no rule matches nothing.
"""

from __future__ import annotations

import json
from typing import Any

from apiripple.intel.risk import OPERATIONS, RISKS
from apiripple.store.db import Store, escape_like, utc_now_iso

_SELECTORS = ("domains", "sources", "page_keys", "tags")
_FILTERS = ("path_prefixes", "methods", "scopes", "risks", "ops")
RULE_KEYS = _SELECTORS + _FILTERS
_MAX_ITEMS = 100
_MAX_LEN = 200


class WatchlistError(ValueError):
    pass


def clean_rules(raw: dict[str, Any]) -> dict[str, list[str]]:
    """Validate and normalise rules; unknown keys are an error, not ignored."""
    unknown = set(raw) - set(RULE_KEYS)
    if unknown:
        raise WatchlistError(f"Unknown rule keys: {', '.join(sorted(unknown))}")
    rules: dict[str, list[str]] = {}
    for key in RULE_KEYS:
        values = raw.get(key) or []
        if not isinstance(values, list):
            raise WatchlistError(f"{key} must be a list")
        items = [str(v).strip() for v in values if str(v).strip()]
        if len(items) > _MAX_ITEMS or any(len(v) > _MAX_LEN for v in items):
            raise WatchlistError(f"{key} is too long")
        if key == "risks" and any(v not in RISKS for v in items):
            raise WatchlistError(f"risks must be from: {', '.join(RISKS)}")
        if key == "ops" and any(v not in OPERATIONS for v in items):
            raise WatchlistError(f"ops must be from: {', '.join(OPERATIONS)}")
        if key == "methods":
            items = [v.upper() for v in items]
        rules[key] = sorted(set(items))
    return rules


def _marks(values: list[str]) -> str:
    return ",".join("?" for _ in values)


def match_clause(rules: dict[str, list[str]]) -> tuple[str, list[Any]]:
    """SQL predicate over ``changes c`` left-joined to ``pages p``; ``0`` when no rule is set."""
    where: list[str] = []
    params: list[Any] = []
    selectors: list[str] = []
    if rules.get("sources"):
        selectors.append(f"c.source_id IN ({_marks(rules['sources'])})")
        params.extend(rules["sources"])
    if rules.get("domains"):
        selectors.append(
            "c.source_id IN (SELECT id FROM sources WHERE domain_id IN "
            f"({_marks(rules['domains'])}))"
        )
        params.extend(rules["domains"])
    if rules.get("page_keys"):
        selectors.append(f"c.page_key IN ({_marks(rules['page_keys'])})")
        params.extend(rules["page_keys"])
    if rules.get("tags"):
        likes = " OR ".join("d.tags_json LIKE ? ESCAPE '\\'" for _ in rules["tags"])
        params.extend(f'%"{escape_like(tag)}"%' for tag in rules["tags"])
        selectors.append(
            "c.source_id IN (SELECT s.id FROM sources s JOIN domains d ON d.id = s.domain_id "
            f"WHERE {likes})"
        )
    if selectors:
        where.append("(" + " OR ".join(selectors) + ")")

    if rules.get("path_prefixes"):
        one = "(c.entity_ref LIKE ? ESCAPE '\\' OR p.display_name LIKE ? ESCAPE '\\')"
        where.append("(" + " OR ".join(one for _ in rules["path_prefixes"]) + ")")
        for value in rules["path_prefixes"]:
            params.extend((f"{escape_like(value)}%", f"% {escape_like(value)}%"))
    if rules.get("methods"):
        one = "p.display_name LIKE ? ESCAPE '\\'"
        where.append("(" + " OR ".join(one for _ in rules["methods"]) + ")")
        params.extend(f"{escape_like(v)} %" for v in rules["methods"])
    if rules.get("scopes"):
        one = "c.detail_json LIKE ? ESCAPE '\\'"
        where.append("(" + " OR ".join(one for _ in rules["scopes"]) + ")")
        params.extend(f"%{escape_like(v)}%" for v in rules["scopes"])
    if rules.get("risks"):
        where.append(f"c.technical_risk IN ({_marks(rules['risks'])})")
        params.extend(rules["risks"])
    if rules.get("ops"):
        where.append(f"c.operation IN ({_marks(rules['ops'])})")
        params.extend(rules["ops"])
    if not where:
        return "0", []
    return " AND ".join(where), params


def _row(row: Any) -> dict[str, Any]:
    item = dict(row)
    stored = json.loads(item.pop("rules_json") or "{}")
    item["rules"] = {k: stored.get(k) or [] for k in RULE_KEYS}
    return item


def list_watchlists(store: Store) -> list[dict[str, Any]]:
    with store.connect() as conn:
        rows = conn.execute("SELECT * FROM watchlists ORDER BY id").fetchall()
    out = []
    for row in rows:
        item = _row(row)
        item["unread"] = unread_count(item["rules"], item["last_seen_change_id"], store)
        out.append(item)
    return out


def get_watchlist(store: Store, watchlist_id: int) -> dict[str, Any] | None:
    with store.connect() as conn:
        row = conn.execute("SELECT * FROM watchlists WHERE id = ?", (watchlist_id,)).fetchone()
    if row is None:
        return None
    item = _row(row)
    item["unread"] = unread_count(item["rules"], item["last_seen_change_id"], store)
    return item


def create_watchlist(
    store: Store, name: str, rules: dict[str, Any], notes: str = ""
) -> dict[str, Any]:
    name = name.strip()
    if not name or len(name) > 120:
        raise WatchlistError("Name is required (at most 120 characters)")
    cleaned = clean_rules(rules)
    now = utc_now_iso()
    with store.connect() as conn:
        cur = conn.execute(
            "INSERT INTO watchlists (name, notes, rules_json, last_seen_change_id, created_at, "
            "updated_at) VALUES (?, ?, ?, (SELECT COALESCE(MAX(id), 0) FROM changes), ?, ?)",
            (name, notes.strip()[:2000], json.dumps(cleaned), now, now),
        )
        new_id = int(cur.lastrowid)
    created = get_watchlist(store, new_id)
    assert created is not None
    return created


def update_watchlist(
    store: Store,
    watchlist_id: int,
    *,
    name: str | None = None,
    rules: dict[str, Any] | None = None,
    notes: str | None = None,
) -> dict[str, Any] | None:
    current = get_watchlist(store, watchlist_id)
    if current is None:
        return None
    new_name = current["name"] if name is None else name.strip()
    if not new_name or len(new_name) > 120:
        raise WatchlistError("Name is required (at most 120 characters)")
    new_rules = current["rules"] if rules is None else clean_rules(rules)
    new_notes = current["notes"] if notes is None else notes.strip()[:2000]
    with store.connect() as conn:
        conn.execute(
            "UPDATE watchlists SET name = ?, notes = ?, rules_json = ?, updated_at = ? "
            "WHERE id = ?",
            (new_name, new_notes, json.dumps(new_rules), utc_now_iso(), watchlist_id),
        )
    return get_watchlist(store, watchlist_id)


def delete_watchlist(store: Store, watchlist_id: int) -> bool:
    """Delete only the watchlist; changes, insights and notes stay (33 section 5)."""
    with store.connect() as conn:
        conn.execute(
            "UPDATE notification_rules SET watchlist_id = NULL, enabled = 0 WHERE watchlist_id = ?",
            (watchlist_id,),
        )
        cur = conn.execute("DELETE FROM watchlists WHERE id = ?", (watchlist_id,))
        return cur.rowcount > 0


def unread_count(rules: dict[str, list[str]], last_seen: int, store: Store) -> int:
    clause, params = match_clause(rules)
    with store.connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM changes c LEFT JOIN pages p ON p.page_key = c.page_key "
            f"WHERE c.id > ? AND c.review_status = 'new' AND c.is_baseline = 0 AND ({clause})",
            (last_seen, *params),
        ).fetchone()
    return int(row["n"])


def mark_seen(store: Store, watchlist_id: int) -> None:
    with store.connect() as conn:
        conn.execute(
            "UPDATE watchlists SET last_seen_change_id = (SELECT COALESCE(MAX(id), 0) FROM "
            "changes) WHERE id = ?",
            (watchlist_id,),
        )


def matching_change_ids(
    store: Store, rules: dict[str, list[str]], change_ids: list[int]
) -> set[int]:
    """Which of ``change_ids`` match ``rules`` (used for watchlist-scoped notifications)."""
    if not change_ids:
        return set()
    clause, params = match_clause(rules)
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT c.id FROM changes c LEFT JOIN pages p ON p.page_key = c.page_key "
            f"WHERE c.id IN ({_marks([str(i) for i in change_ids])}) AND ({clause})",
            (*change_ids, *params),
        ).fetchall()
    return {int(r["id"]) for r in rows}
