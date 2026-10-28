from __future__ import annotations

import os
import socket
from datetime import datetime, timezone
from typing import Any

from apiripple.store.db import Store, utc_now_iso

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
        dt = dt.replace(tzinfo=timezone.utc)
    age = datetime.now(timezone.utc) - dt.astimezone(timezone.utc)
    return age.total_seconds() > LEASE_SECONDS


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def try_acquire_sync_lock(store: Store, pid: int) -> tuple[bool, str | None]:
    """Cross-process lock for sync staging (B-M18)."""
    existing = store.get_app_state(LOCK_KEY)
    if isinstance(existing, dict):
        holder = int(existing.get("pid") or 0)
        acquired = existing.get("acquired_at")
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
