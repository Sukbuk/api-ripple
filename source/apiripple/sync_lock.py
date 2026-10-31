from __future__ import annotations

import os
import socket
import sys
from datetime import UTC, datetime
from typing import Any

from apiripple.store.db import Store, utc_now_iso

_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_ERROR_ACCESS_DENIED = 5
_STILL_ACTIVE = 259

LOCK_KEY = "sync_lock"
STALE_HOURS = 6
LEASE_SECONDS = 120


def _parse_iso(ts: str) -> datetime | None:
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def _lock_stale(existing: dict[str, Any]) -> bool:
    holder = int(existing.get("pid") or 0)
    if holder and not _pid_alive(holder):
        return True
    acquired_at = existing.get("heartbeat_at") or existing.get("acquired_at")
    if not acquired_at:
        return True
    dt = _parse_iso(acquired_at)
    if not dt:
        return True
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    age = datetime.now(UTC) - dt.astimezone(UTC)
    return age.total_seconds() > LEASE_SECONDS


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        return _pid_alive_windows(pid)
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True  # it exists; it just belongs to someone else
    except OSError:
        return False
    return True


def pid_alive(pid: int) -> bool:
    """Whether ``pid`` refers to a live process (cross-platform, including non-child on Windows)."""
    return _pid_alive(pid)


def _pid_alive_windows(pid: int) -> bool:
    """``os.kill(pid, 0)`` raises WinError 87 for any process that is not our child, so ask
    Windows directly whether the process has exited."""
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = ctypes.c_void_p
    handle = kernel32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return ctypes.get_last_error() == _ERROR_ACCESS_DENIED  # exists, but not ours to open
    try:
        code = ctypes.c_ulong()
        if kernel32.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(code)):
            return code.value == _STILL_ACTIVE
        return True
    finally:
        kernel32.CloseHandle(ctypes.c_void_p(handle))


def try_acquire_sync_lock(store: Store, pid: int) -> tuple[bool, str | None]:
    """Cross-process lock for sync staging (B-M18)."""
    existing = store.get_app_state(LOCK_KEY)
    if isinstance(existing, dict):
        holder = int(existing.get("pid") or 0)
        if holder and holder != pid and _pid_alive(holder) and not _lock_stale(existing):
            host = existing.get("host", "?")
            return False, f"Sync already running (pid {holder} on {host})"
    now = utc_now_iso()
    payload: dict[str, Any] = {
        "pid": pid,
        "acquired_at": now,
        "heartbeat_at": now,
        "host": socket.gethostname(),
    }
    store.set_app_state(LOCK_KEY, payload)
    return True, None


def foreign_sync_lock(store: Store, pid: int) -> str | None:
    """A message when another live process holds the global lock (reparse), else ``None``."""
    existing = store.get_app_state(LOCK_KEY)
    if isinstance(existing, dict):
        holder = int(existing.get("pid") or 0)
        if holder and holder != pid and _pid_alive(holder) and not _lock_stale(existing):
            return f"Sync already running (pid {holder} on {existing.get('host', '?')})"
    return None


def refresh_sync_lock_heartbeat(store: Store, pid: int) -> None:
    existing = store.get_app_state(LOCK_KEY)
    if not isinstance(existing, dict):
        return
    if int(existing.get("pid") or 0) != pid:
        return
    existing["heartbeat_at"] = utc_now_iso()
    store.set_app_state(LOCK_KEY, existing)


def release_sync_lock(store: Store, pid: int) -> None:
    existing = store.get_app_state(LOCK_KEY)
    if isinstance(existing, dict) and int(existing.get("pid") or 0) == pid:
        store.delete_app_state(LOCK_KEY)


# -- per-source locks (v4 A3) --------------------------------------------------------------
#
# One lock per source, so two sources run side by side while a second request for the same
# source is refused with ``SOURCE_BUSY``. The check and the write happen in one immediate
# transaction, so two processes cannot both win. A lock is stale when its holder is gone or
# its heartbeat is older than ``LEASE_SECONDS``; the holder refreshes it between batches.

SOURCE_LOCK_PREFIX = "source_lock:"


class SourceBusyError(Exception):
    code = "SOURCE_BUSY"
    status = 409

    def __init__(self, source_id: str, active_run_id: int | None, holder: str = "") -> None:
        note = f" ({holder})" if holder else ""
        super().__init__(f"Source {source_id} is already running{note}")
        self.source_id = source_id
        self.active_run_id = active_run_id


def _source_lock_live(existing: Any) -> bool:
    if not isinstance(existing, dict):
        return False
    holder = int(existing.get("pid") or 0)
    if holder and not _pid_alive(holder):
        return False
    return not _lock_stale(existing)


def try_acquire_source_lock(
    store: Store, source_id: str, pid: int, token: str
) -> tuple[bool, dict[str, Any] | None]:
    """Take ``source:<id>``. Returns ``(True, None)`` or ``(False, current holder)``."""
    import json

    key = SOURCE_LOCK_PREFIX + source_id
    now = utc_now_iso()
    payload = {
        "pid": pid,
        "token": token,
        "acquired_at": now,
        "heartbeat_at": now,
        "host": socket.gethostname(),
        "run_id": None,
    }
    with store.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT value_json FROM app_state WHERE key = ?", (key,)).fetchone()
        if row:
            existing = json.loads(row["value_json"])
            if _source_lock_live(existing):
                return False, existing
        conn.execute(
            """
            INSERT INTO app_state (key, value_json, updated_at) VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json,
                updated_at = excluded.updated_at
            """,
            (key, json.dumps(payload), now),
        )
    return True, None


def update_source_lock(store: Store, source_id: str, token: str, **fields: Any) -> None:
    """Refresh the heartbeat (and optionally ``run_id``) while the caller still holds the lock."""
    key = SOURCE_LOCK_PREFIX + source_id
    existing = store.get_app_state(key)
    if not isinstance(existing, dict) or existing.get("token") != token:
        return
    existing.update(fields)
    existing["heartbeat_at"] = utc_now_iso()
    store.set_app_state(key, existing)


def release_source_lock(store: Store, source_id: str, token: str) -> None:
    key = SOURCE_LOCK_PREFIX + source_id
    existing = store.get_app_state(key)
    if isinstance(existing, dict) and existing.get("token") == token:
        store.delete_app_state(key)


def active_source_locks(store: Store) -> dict[str, dict[str, Any]]:
    """Live per-source locks, keyed by source id (used to refuse a global reparse)."""
    import json

    out: dict[str, dict[str, Any]] = {}
    with store.connect() as conn:
        rows = conn.execute(
            "SELECT key, value_json FROM app_state WHERE key LIKE ?", (SOURCE_LOCK_PREFIX + "%",)
        ).fetchall()
    for row in rows:
        value = json.loads(row["value_json"])
        if _source_lock_live(value):
            out[row["key"][len(SOURCE_LOCK_PREFIX) :]] = value
    return out
