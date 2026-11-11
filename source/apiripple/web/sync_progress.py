"""Aggregate progress for multi-source sync jobs (one overall %, per-source page counts)."""

from __future__ import annotations

import re
import time
from typing import Any

from apiripple.store.db import Store
from apiripple.web.event_bus import JobEvent
from apiripple.web.progress import ProgressReporter

_SOURCE_RE = re.compile(r"^([^:]{1,120}):\s*(\d+)/(\d+)\s*$")


def parse_source_page_message(message: str) -> tuple[str, int, int] | None:
    m = _SOURCE_RE.match(message.strip())
    if not m:
        return None
    return m.group(1).strip(), int(m.group(2)), int(m.group(3))


class MultiSourceSyncProgress:
    """Equal weight per source; in-flight sources contribute done/total within their slot."""

    def __init__(self, store: Store, job_id: int, reporter: ProgressReporter | None) -> None:
        self.store = store
        self.job_id = job_id
        self.reporter = reporter
        self._sources_total = 0
        self._sources_done = 0
        self._active: dict[str, tuple[int, int]] = {}
        self._current_source = ""
        self._last_flush = 0.0
        self._throttle_s = 0.25

    def begin(self, source_ids: list[str]) -> None:
        self._sources_total = len(source_ids)
        self._sources_done = 0
        self._active.clear()
        self._current_source = ""
        self._publish(message="Preparing sync…", force=True)

    def on_source_pages(self, message: str, done: int, total: int) -> None:
        parsed = parse_source_page_message(message)
        if parsed:
            source_id, d, t = parsed
            self._current_source = source_id
            self._active[source_id] = (d if d >= 0 else done, t if t > 0 else total)
        else:
            self._active[self._current_source or "_"] = (done, total)
        self._publish(message=message)

    def on_source_finished(self, source_id: str) -> None:
        self._sources_done = min(self._sources_total, self._sources_done + 1)
        self._active.pop(source_id, None)
        if self._current_source == source_id:
            self._current_source = ""
        self._publish(message=f"Finished {source_id}", force=True)

    def _overall_pct(self) -> float | None:
        if self._sources_total <= 0:
            return None
        partial = 0.0
        for done, total in self._active.values():
            if total > 0:
                partial += min(1.0, done / total)
        return round(100.0 * (self._sources_done + partial) / self._sources_total, 1)

    def _publish(self, *, message: str, force: bool = False) -> None:
        now = time.monotonic()
        if not force and (now - self._last_flush) < self._throttle_s:
            return
        self._last_flush = now

        done, total, unit = None, None, "pages"
        if self._current_source and self._current_source in self._active:
            done, total = self._active[self._current_source]
        elif len(self._active) == 1:
            sid = next(iter(self._active))
            self._current_source = sid
            done, total = self._active[sid]

        overall = self._overall_pct()
        progress: dict[str, Any] = {
            "done": done,
            "total": total,
            "unit": unit,
            "pct": overall,
            "overall_pct": overall,
            "sources_total": self._sources_total,
            "sources_done": self._sources_done,
            "current_source": self._current_source or None,
            "message": message,
            "phase_key": "fetch",
        }
        self.store.update_job(self.job_id, progress=progress, message=message)
        if self.reporter is not None:
            self.reporter.bus.publish_threadsafe(
                self.reporter.loop,
                JobEvent(
                    "job_progress",
                    self.job_id,
                    {
                        "done": done,
                        "total": total,
                        "unit": unit,
                        "pct": overall,
                        "overall_pct": overall,
                        "sources_total": self._sources_total,
                        "sources_done": self._sources_done,
                        "current_source": self._current_source or None,
                        "message": message,
                    },
                ),
            )
