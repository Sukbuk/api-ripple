from __future__ import annotations

import os
import socket
from datetime import datetime, timezone
from typing import Any

from tas_sync.store.db import Store, utc_now_iso

LOCK_KEY = "sync_lock"
STALE_HOURS = 6


def _parse_iso(ts: str) -> datetime | None:
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def _lock_stale(acquired_at: str | None, hours: float = STALE_HOURS) -> bool:
    if not acquired_at:
        return True
    dt = _parse_iso(acquired_at)
    if not dt:
        return True
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    age = datetime.now(timezone.utc) - dt.astimezone(timezone.utc)
    return age.total_seconds() > hours * 3600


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
        if holder and holder != pid and _pid_alive(holder) and not _lock_stale(acquired):
            host = existing.get("host", "?")
            return False, f"Sync already running (pid {holder} on {host})"
    payload: dict[str, Any] = {
        "pid": pid,
        "acquired_at": utc_now_iso(),
        "host": socket.gethostname(),
    }
    store.set_app_state(LOCK_KEY, payload)
    return True, None


def release_sync_lock(store: Store, pid: int) -> None:
    existing = store.get_app_state(LOCK_KEY)
    if isinstance(existing, dict) and int(existing.get("pid") or 0) == pid:
        store.delete_app_state(LOCK_KEY)
