"""SQLite access for domains, sources and targets."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from typing import Any

from apiripple.registry.urls import (
    HostNotAllowedError,
    canonicalize_url,
    host_allowed,
    host_of,
    validate_allowed_host,
)
from apiripple.store.db import Store, utc_now_iso


class RegistryError(Exception):
    code = "VALIDATION_ERROR"
    status = 422


class NotFoundError(RegistryError):
    code = "NOT_FOUND"
    status = 404


class ConflictError(RegistryError):
    code = "CONFLICT"
    status = 409


class StaleRevisionError(ConflictError):
    code = "STALE_REVISION"


def _loads(raw: str | None, default: Any) -> Any:
    return json.loads(raw) if raw else default


def _dump(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def _opt_dump(value: Any) -> str | None:
    return _dump(value) if value else None


def _domain(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    item["tags"] = _loads(item.pop("tags_json"), [])
    item["defaults"] = _loads(item.pop("defaults_json"), {})
    item["schedule"] = _loads(item.pop("schedule_json"), None)
    item["discovery"] = _loads(item.pop("discovery_json", None), None)
    item["last_scan"] = _loads(item.pop("discovery_scan_json", None), None)
    item["enabled"] = bool(item["enabled"])
    return item


def _candidate(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    item["seen_from"] = _loads(item.pop("seen_from_json"), [])
    return item


def _source(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    item["adapter_config"] = _loads(item.pop("adapter_config_json"), {})
    item["policy"] = _loads(item.pop("policy_json"), {})
    item["schedule"] = _loads(item.pop("schedule_json"), None)
    item["allowed_hosts"] = _loads(item.pop("allowed_hosts_json"), [])
    item["scope"] = _loads(item.pop("scope_json"), None)
    item["enabled"] = bool(item["enabled"])
    return item


def _target(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    item["options"] = _loads(item.pop("options_json"), {})
    item["last_check"] = _loads(item.pop("last_check_json"), None)
    item["enabled"] = bool(item["enabled"])
    return item


Columns = dict[str, tuple[str, Callable[[Any], Any]]]

_DOMAIN_COLUMNS: Columns = {
    "display_name": ("display_name", str),
    "description": ("description", str),
    "tags": ("tags_json", _dump),
    "defaults": ("defaults_json", _dump),
    "schedule": ("schedule_json", _opt_dump),
    "discovery": ("discovery_json", _opt_dump),
    "enabled": ("enabled", int),
}

_SOURCE_COLUMNS: Columns = {
    "display_name": ("display_name", str),
    "adapter_config": ("adapter_config_json", _dump),
    "policy": ("policy_json", _dump),
    "schedule": ("schedule_json", _opt_dump),
    "allowed_hosts": ("allowed_hosts_json", _dump),
    "scope": ("scope_json", _opt_dump),
    "enabled": ("enabled", int),
}


def _clean_hosts(hosts: list[str]) -> list[str]:
    return sorted({validate_allowed_host(h) for h in hosts})


def _insert_target(
    conn: sqlite3.Connection,
    source_id: str,
    role: str,
    url: str,
    label: str,
    options: dict[str, Any] | None,
) -> dict[str, Any]:
    canonical = canonicalize_url(url)
    existing = conn.execute(
        "SELECT * FROM source_targets WHERE source_id = ? AND role = ? AND url_canonical = ?",
        (source_id, role, canonical),
    ).fetchone()
    if existing:
        return _target(existing)
    position = conn.execute(
        "SELECT COALESCE(MAX(position) + 1, 0) FROM source_targets WHERE source_id = ?",
        (source_id,),
    ).fetchone()[0]
    cur = conn.execute(
        """
        INSERT INTO source_targets (source_id, role, url, url_canonical, label, position,
            options_json) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (source_id, role, url.strip(), canonical, label, position, _dump(options or {})),
    )
    row = conn.execute("SELECT * FROM source_targets WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _target(row)


class RegistryRepo:
    def __init__(self, store: Store) -> None:
        self.store = store

    # -- domains ---------------------------------------------------------------------------

    def list_domains(self, *, include_archived: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT * FROM domains"
        if not include_archived:
            sql += " WHERE archived_at IS NULL"
        with self.store.connect() as conn:
            return [_domain(r) for r in conn.execute(sql + " ORDER BY id")]

    def get_domain(self, domain_id: str) -> dict[str, Any] | None:
        with self.store.connect() as conn:
            row = conn.execute("SELECT * FROM domains WHERE id = ?", (domain_id,)).fetchone()
        return _domain(row) if row else None

    def require_domain(self, domain_id: str) -> dict[str, Any]:
        found = self.get_domain(domain_id)
        if not found:
            raise NotFoundError(f"Domain not found: {domain_id}")
        return found

    def create_domain(
        self,
        domain_id: str,
        display_name: str,
        vault_folder: str,
        *,
        description: str = "",
        tags: list[str] | None = None,
        defaults: dict[str, Any] | None = None,
        schedule: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        now = utc_now_iso()
        try:
            with self.store.connect() as conn:
                conn.execute(
                    """
                    INSERT INTO domains (id, display_name, description, tags_json, vault_folder,
                        defaults_json, schedule_json, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        domain_id,
                        display_name,
                        description,
                        _dump(tags or []),
                        vault_folder,
                        _dump(defaults or {}),
                        _opt_dump(schedule),
                        now,
                        now,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise ConflictError(f"Domain id or vault folder already exists: {domain_id}") from exc
        return self.require_domain(domain_id)

    def update_domain(
        self, domain_id: str, revision: int, changes: dict[str, Any]
    ) -> dict[str, Any]:
        """Patch editable fields. ``id`` and ``vault_folder`` are immutable (ARC-INV-1, 3)."""
        self._patch("domains", domain_id, revision, changes, _DOMAIN_COLUMNS)
        return self.require_domain(domain_id)

    def set_domain_archived(self, domain_id: str, archived: bool) -> dict[str, Any]:
        self.require_domain(domain_id)
        self._set_archived("domains", domain_id, archived)
        return self.require_domain(domain_id)

    # -- sources ---------------------------------------------------------------------------

    def list_sources(
        self, *, domain_id: str | None = None, include_archived: bool = False
    ) -> list[dict[str, Any]]:
        clauses: list[str] = ["1=1"]
        params: list[Any] = []
        if domain_id:
            clauses.append("domain_id = ?")
            params.append(domain_id)
        if not include_archived:
            clauses.append("archived_at IS NULL")
        with self.store.connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM sources WHERE {' AND '.join(clauses)} ORDER BY domain_id, id",
                params,
            )
            return [_source(r) for r in rows]

    def get_source(self, source_id: str) -> dict[str, Any] | None:
        with self.store.connect() as conn:
            row = conn.execute("SELECT * FROM sources WHERE id = ?", (source_id,)).fetchone()
        return _source(row) if row else None

    def require_source(self, source_id: str) -> dict[str, Any]:
        found = self.get_source(source_id)
        if not found:
            raise NotFoundError(f"Source not found: {source_id}")
        return found

    def create_source(
        self,
        source_id: str,
        domain_id: str,
        display_name: str,
        adapter: str,
        vault_subfolder: str,
        *,
        adapter_config: dict[str, Any] | None = None,
        policy: dict[str, Any] | None = None,
        schedule: dict[str, Any] | None = None,
        allowed_hosts: list[str] | None = None,
        scope: dict[str, Any] | None = None,
        enabled: bool = True,
    ) -> dict[str, Any]:
        self.require_domain(domain_id)
        hosts = _clean_hosts(allowed_hosts or [])
        now = utc_now_iso()
        try:
            with self.store.connect() as conn:
                conn.execute(
                    """
                    INSERT INTO sources (id, domain_id, display_name, adapter, adapter_config_json,
                        policy_json, schedule_json, vault_subfolder, allowed_hosts_json,
                        scope_json, enabled, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        source_id,
                        domain_id,
                        display_name,
                        adapter,
                        _dump(adapter_config or {}),
                        _dump(policy or {}),
                        _opt_dump(schedule),
                        vault_subfolder,
                        _dump(hosts),
                        _opt_dump(scope),
                        int(enabled),
                        now,
                        now,
                    ),
                )
                conn.execute(
                    "INSERT OR IGNORE INTO source_state (source_id) VALUES (?)", (source_id,)
                )
        except sqlite3.IntegrityError as exc:
            raise ConflictError(
                f"Source id exists, or the folder is already used in the domain: {source_id}"
            ) from exc
        return self.require_source(source_id)

    def update_source(
        self, source_id: str, revision: int, changes: dict[str, Any]
    ) -> dict[str, Any]:
        """Patch editable fields. ``id`` and ``adapter`` are immutable (ARC-INV-1, 2)."""
        if "allowed_hosts" in changes:
            changes = {**changes, "allowed_hosts": _clean_hosts(changes["allowed_hosts"])}
        self._patch("sources", source_id, revision, changes, _SOURCE_COLUMNS)
        return self.require_source(source_id)

    def set_source_archived(self, source_id: str, archived: bool) -> dict[str, Any]:
        self.require_source(source_id)
        self._set_archived("sources", source_id, archived)
        return self.require_source(source_id)

    # -- targets ---------------------------------------------------------------------------

    def list_targets(self, source_id: str) -> list[dict[str, Any]]:
        with self.store.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM source_targets WHERE source_id = ? ORDER BY position, id",
                (source_id,),
            )
            return [_target(r) for r in rows]

    def add_target(
        self,
        source_id: str,
        role: str,
        url: str,
        *,
        label: str = "",
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Add a target; the same canonical URL and role on a source returns the existing row."""
        self.require_source(source_id)
        with self.store.connect() as conn:
            return _insert_target(conn, source_id, role, url, label, options)

    def delete_target(self, source_id: str, target_id: int) -> None:
        with self.store.connect() as conn:
            cur = conn.execute(
                "DELETE FROM source_targets WHERE id = ? AND source_id = ?", (target_id, source_id)
            )
            if not cur.rowcount:
                raise NotFoundError(f"Target not found: {target_id}")

    # -- discovery candidates (ROADMAP §11) --------------------------------------------------

    def list_candidates(
        self, domain_id: str, *, status: str = "open", limit: int = 200
    ) -> list[dict[str, Any]]:
        with self.store.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM source_candidates WHERE domain_id = ? AND status = ? "
                "ORDER BY inlinks DESC, url_canonical LIMIT ?",
                (domain_id, status, limit),
            )
            return [_candidate(r) for r in rows]

    def candidate_statuses(self, domain_id: str) -> dict[str, str]:
        """Every URL ever suggested in the domain, with its status (open, accepted, dismissed)."""
        with self.store.connect() as conn:
            rows = conn.execute(
                "SELECT url_canonical, status FROM source_candidates WHERE domain_id = ?",
                (domain_id,),
            )
            return {r["url_canonical"]: r["status"] for r in rows}

    def record_scan(
        self, domain_id: str, found: list[dict[str, Any]], report: dict[str, Any]
    ) -> None:
        """Upsert open suggestions and store the scan report, in one transaction.

        ``found`` rows carry ``source_id``, ``url``, ``url_canonical``, ``label``, ``inlinks`` and
        ``seen_from``. A decided (accepted or dismissed) row is never reopened.
        """
        now = utc_now_iso()
        with self.store.connect() as conn:
            for item in found:
                conn.execute(
                    """
                    INSERT INTO source_candidates (domain_id, source_id, url, url_canonical,
                        label, inlinks, seen_from_json, first_seen_at, last_seen_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(domain_id, url_canonical) DO UPDATE SET
                        source_id = excluded.source_id, label = excluded.label,
                        inlinks = excluded.inlinks, seen_from_json = excluded.seen_from_json,
                        last_seen_at = excluded.last_seen_at
                    WHERE source_candidates.status = 'open'
                    """,
                    (
                        domain_id,
                        item["source_id"],
                        item["url"],
                        item["url_canonical"],
                        item["label"],
                        item["inlinks"],
                        _dump(item["seen_from"]),
                        now,
                        now,
                    ),
                )
            conn.execute(
                "UPDATE domains SET discovery_scan_json = ? WHERE id = ?",
                (_dump(report), domain_id),
            )

    def review_candidates(
        self,
        ids: list[int],
        action: str,
        *,
        source_id: str | None = None,
        max_targets: int,
    ) -> list[dict[str, Any]]:
        """Accept (add each URL as a ``page`` target) or dismiss open suggestions.

        All or nothing: one transaction, and any refusal leaves every row as it was.
        """
        if action not in ("accept", "dismiss"):
            raise RegistryError("action must be accept or dismiss")
        now = utc_now_iso()
        with self.store.connect() as conn:
            rows = []
            for cid in dict.fromkeys(ids):
                row = conn.execute(
                    "SELECT * FROM source_candidates WHERE id = ?", (cid,)
                ).fetchone()
                if not row:
                    raise NotFoundError(f"Suggestion not found: {cid}")
                if row["status"] != "open":
                    raise ConflictError(f"Suggestion {cid} is already {row['status']}")
                rows.append(row)
            for row in rows:
                target_source = row["source_id"]
                if action == "accept":
                    target_source = source_id or row["source_id"]
                    self._accept_into(conn, row, target_source, max_targets)
                conn.execute(
                    "UPDATE source_candidates SET status = ?, source_id = ?, decided_at = ? "
                    "WHERE id = ?",
                    (
                        "accepted" if action == "accept" else "dismissed",
                        target_source,
                        now,
                        row["id"],
                    ),
                )
            return [
                _candidate(
                    conn.execute(
                        "SELECT * FROM source_candidates WHERE id = ?", (row["id"],)
                    ).fetchone()
                )
                for row in rows
            ]

    @staticmethod
    def _accept_into(
        conn: sqlite3.Connection, row: sqlite3.Row, source_id: str, max_targets: int
    ) -> None:
        src = conn.execute(
            "SELECT * FROM sources WHERE id = ? AND archived_at IS NULL", (source_id,)
        ).fetchone()
        if not src or src["domain_id"] != row["domain_id"] or src["adapter"] != "url_list":
            raise RegistryError(
                f"{source_id} is not a Web pages source in domain {row['domain_id']}"
            )
        if not host_allowed(host_of(row["url"]), _loads(src["allowed_hosts_json"], [])):
            raise HostNotAllowedError(
                f"{host_of(row['url'])} is not an allowed host of {source_id}"
            )
        count = conn.execute(
            "SELECT COUNT(*) FROM source_targets WHERE source_id = ? AND role = 'page'",
            (source_id,),
        ).fetchone()[0]
        if count >= max_targets:
            raise ConflictError(f"{source_id} already has {count} pages, the most it can hold")
        _insert_target(conn, source_id, "page", row["url"], row["label"], None)

    # -- shared ----------------------------------------------------------------------------

    def _set_archived(self, table: str, key: str, archived: bool) -> None:
        now = utc_now_iso()
        with self.store.connect() as conn:
            conn.execute(
                f"UPDATE {table} SET archived_at = ?, updated_at = ?, revision = revision + 1 "
                "WHERE id = ?",
                (now if archived else None, now, key),
            )

    def _patch(
        self, table: str, key: str, revision: int, changes: dict[str, Any], columns: Columns
    ) -> None:
        unknown = set(changes) - set(columns)
        if unknown:
            raise RegistryError(f"Fields cannot be changed: {', '.join(sorted(unknown))}")
        assignments = [f"{columns[k][0]} = ?" for k in changes]
        params = [columns[k][1](v) for k, v in changes.items()]
        assignments += ["updated_at = ?", "revision = revision + 1"]
        with self.store.connect() as conn:
            cur = conn.execute(
                f"UPDATE {table} SET {', '.join(assignments)} WHERE id = ? AND revision = ?",
                [*params, utc_now_iso(), key, revision],
            )
            if cur.rowcount:
                return
            if not conn.execute(f"SELECT 1 FROM {table} WHERE id = ?", (key,)).fetchone():
                raise NotFoundError(f"Not found: {key}")
        raise StaleRevisionError(f"{key} was changed elsewhere; reload and retry")
