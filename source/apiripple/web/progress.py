from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import Any

import os

from apiripple.store.db import Store, utc_now_iso
from apiripple.sync_lock import refresh_sync_lock_heartbeat
from apiripple.web.event_bus import EventBus, JobEvent

_LOG = logging.getLogger("apiripple.jobs")
_LEVELS = {
    "debug": logging.DEBUG,
    "info": logging.INFO,
    "warning": logging.WARNING,
    "error": logging.ERROR,
}


class JobCancelled(Exception):
    """Cooperative job cancellation."""


class ProgressReporter:
    """Thread-safe progress writer (DB + SSE), throttled to ~250 ms."""

    def __init__(
        self,
        *,
        job_id: int,
        store: Store,
        loop: asyncio.AbstractEventLoop,
        bus: EventBus,
        cancel_event: threading.Event,
        throttle_s: float = 0.25,
    ) -> None:
        self.job_id = job_id
        self.store = store
        self.loop = loop
        self.bus = bus
        self.cancel_event = cancel_event
        self.throttle_s = throttle_s
        self._lock = threading.Lock()
        self._last_flush = 0.0
        self._phase_key = ""
        self._phase_index = 0
        self._phase_count = 1
        self._done = 0
        self._total: int | None = None
        self._unit = "step"
        self._started = time.monotonic()

    def check_cancel(self) -> None:
        if self.cancel_event.is_set() or self.store.is_job_cancelled(self.job_id):
            raise JobCancelled()

    def phase(
        self,
        key: str,
        *,
        index: int,
        count: int,
        label: str | None = None,
        total: int | None = None,
        unit: str = "step",
    ) -> None:
        with self._lock:
            self._phase_key = key
            self._phase_index = index
            self._phase_count = count
            self._done = 0
            self._total = total
            self._unit = unit
        self.store.update_job(
            self.job_id,
            phase_key=key,
            phase_index=index,
            phase_count=count,
            message=label or key,
        )
        self.bus.publish_threadsafe(
            self.loop,
            JobEvent(
                "job_phase",
                self.job_id,
                {
                    "phase_key": key,
                    "index": index,
                    "count": count,
                    "label": label or key,
                },
            ),
        )
        if total is not None:
            self._flush(force=True)
        self.check_cancel()

    def advance(self, n: int = 1, message: str | None = None) -> None:
        refresh_sync_lock_heartbeat(self.store, os.getpid())
        with self._lock:
            self._done += n
            if message:
                msg = message
            else:
                msg = f"{self._phase_key}: {self._done}"
        self.store.update_job(self.job_id, message=msg)
        self._flush(message=msg)

    def log(self, level: str, message: str) -> None:
        py_level = _LEVELS.get(level.lower(), logging.INFO)
        _LOG.log(py_level, message, extra={"job_id": self.job_id})
        log_id = self.store.append_job_log(self.job_id, level, message)
        self.bus.publish_threadsafe(
            self.loop,
            JobEvent("job_log", self.job_id, {"level": level, "message": message, "log_id": log_id}),
        )

    def _flush(self, *, force: bool = False, message: str | None = None) -> None:
        now = time.monotonic()
        if not force and (now - self._last_flush) < self.throttle_s:
            return
        self._last_flush = now
        with self._lock:
            done = self._done
            total = self._total
            unit = self._unit
            phase_key = self._phase_key
        pct: float | None = None
        eta_s: float | None = None
        if total and total > 0:
            pct = min(100.0, round(100.0 * done / total, 1))
            elapsed = now - self._started
            if done > 0:
                eta_s = round((elapsed / done) * (total - done), 1)
        progress = {
            "done": done,
            "total": total,
            "unit": unit,
            "pct": pct,
            "eta_s": eta_s,
            "phase_key": phase_key,
            "message": message,
        }
        self.store.update_job(self.job_id, progress=progress)
        self.bus.publish_threadsafe(
            self.loop,
            JobEvent(
                "job_progress",
                self.job_id,
                {
                    "done": done,
                    "total": total,
                    "unit": unit,
                    "pct": pct,
                    "eta_s": eta_s,
                    "message": message,
                },
            ),
        )
        self.check_cancel()

    def publish_data_changed(self, resources: list[str]) -> None:
        self.bus.publish_threadsafe(
            self.loop,
            JobEvent("data_changed", self.job_id, {"resources": resources}),
        )
