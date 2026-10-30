from __future__ import annotations

import asyncio
import json
import secrets
from collections import deque
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

RING_SIZE = 500
SUBSCRIBER_QUEUE_MAX = 64
HEARTBEAT_SSE = ": heartbeat\n\n"
BOOT_EPOCH = secrets.token_hex(4)


def _seq_from_event_id(event_id: str) -> int | None:
    if ":" not in event_id:
        return None
    try:
        return int(event_id.split(":", 1)[1])
    except ValueError:
        return None


@dataclass
class JobEvent:
    type: str
    job_id: int | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    event_id: str | None = None

    def to_sse(self) -> str:
        data = json.dumps({"type": self.type, "job_id": self.job_id, **self.payload})
        lines = []
        if self.event_id is not None:
            lines.append(f"id: {self.event_id}")
        lines.append(f"event: {self.type}")
        lines.append(f"data: {data}")
        lines.append("")
        return "\n".join(lines) + "\n"


class EventBus:
    def __init__(self) -> None:
        self._subscribers: list[asyncio.Queue[JobEvent | None]] = []
        self._lock = asyncio.Lock()
        self._next_seq = 0
        self._ring: deque[tuple[str, str]] = deque(maxlen=RING_SIZE)
        self.boot_epoch = BOOT_EPOCH

    def _assign_id(self, event: JobEvent) -> JobEvent:
        self._next_seq += 1
        event.event_id = f"{self.boot_epoch}:{self._next_seq}"
        self._ring.append((event.event_id, event.to_sse()))
        return event

    def replay_after(self, last_id: str | None) -> list[str]:
        if not last_id:
            return []
        last = str(last_id).strip()
        if not last.startswith(f"{self.boot_epoch}:"):
            return []
        last_seq = _seq_from_event_id(last)
        if last_seq is None:
            return []
        out: list[str] = []
        for eid, line in self._ring:
            seq = _seq_from_event_id(eid)
            if seq is not None and seq > last_seq:
                out.append(line)
        return out

    def snapshot_sse(self, job: dict[str, Any] | None) -> str:
        """Initial job state for new SSE clients — not stored in the replay ring (PLAT-16)."""
        ev = JobEvent(
            "snapshot",
            job_id=job.get("id") if job else None,
            payload={"job": job, "boot_epoch": self.boot_epoch},
        )
        return ev.to_sse()

    async def subscribe(
        self, *, replay_after: str | None = None, heartbeat_s: float | None = None
    ) -> AsyncIterator[str]:
        """Yield SSE lines; emits a comment heartbeat after ``heartbeat_s`` of silence."""
        queue: asyncio.Queue[JobEvent | None] = asyncio.Queue(maxsize=SUBSCRIBER_QUEUE_MAX)
        async with self._lock:
            self._subscribers.append(queue)
        try:
            for line in self.replay_after(replay_after):
                yield line
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=heartbeat_s)
                except TimeoutError:
                    yield HEARTBEAT_SSE
                    continue
                if event is None:
                    break
                yield event.to_sse()
        finally:
            async with self._lock:
                if queue in self._subscribers:
                    self._subscribers.remove(queue)

    async def publish(self, event: JobEvent) -> None:
        event = self._assign_id(event)
        async with self._lock:
            subs = list(self._subscribers)
        for q in subs:
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                try:
                    q.get_nowait()
                except asyncio.QueueEmpty:
                    pass
                try:
                    q.put_nowait(event)
                except asyncio.QueueFull:
                    pass

    def publish_threadsafe(self, loop: asyncio.AbstractEventLoop, event: JobEvent) -> None:
        asyncio.run_coroutine_threadsafe(self.publish(event), loop)


event_bus = EventBus()
