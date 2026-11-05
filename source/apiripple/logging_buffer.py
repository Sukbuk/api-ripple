"""In-memory ring buffer for live log tail in the dashboard diagnostics drawer."""

from __future__ import annotations

import logging
import threading
from collections import deque
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

_MAX_LINES = 4000


@dataclass(frozen=True)
class BufferedLogLine:
    seq: int
    ts: str
    level: str
    logger: str
    message: str


class RingBufferHandler(logging.Handler):
    def __init__(self, max_lines: int = _MAX_LINES) -> None:
        super().__init__()
        self._max_lines = max_lines
        self._lines: deque[BufferedLogLine] = deque(maxlen=max_lines)
        self._seq = 0
        self._lock = threading.Lock()

    def emit(self, record: logging.LogRecord) -> None:
        try:
            msg = self.format(record)
        except Exception:
            self.handleError(record)
            return
        ts = datetime.fromtimestamp(record.created, tz=UTC).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        line = BufferedLogLine(
            seq=0,
            ts=ts,
            level=record.levelname,
            logger=record.name,
            message=msg,
        )
        with self._lock:
            self._seq += 1
            self._lines.append(
                BufferedLogLine(
                    seq=self._seq,
                    ts=line.ts,
                    level=line.level,
                    logger=line.logger,
                    message=line.message,
                )
            )

    def recent(self, *, after_seq: int = 0, limit: int = 200) -> tuple[list[dict[str, Any]], int]:
        limit = max(1, min(limit, 500))
        with self._lock:
            max_seq = self._seq
            if after_seq <= 0:
                picked = list(self._lines)[-limit:]
            else:
                picked = [ln for ln in self._lines if ln.seq > after_seq][-limit:]
        return [asdict(ln) for ln in picked], max_seq


_HANDLER: RingBufferHandler | None = None


def install_ring_buffer_handler(root: logging.Logger) -> RingBufferHandler:
    global _HANDLER
    if _HANDLER is None:
        handler = RingBufferHandler()
        handler.setFormatter(
            logging.Formatter("%(message)s"),
        )
        root.addHandler(handler)
        _HANDLER = handler
    return _HANDLER


def recent_log_lines(*, after_seq: int = 0, limit: int = 200) -> tuple[list[dict[str, Any]], int]:
    if _HANDLER is None:
        return [], 0
    return _HANDLER.recent(after_seq=after_seq, limit=limit)
