from __future__ import annotations

import asyncio
import json
from collections import deque
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

RING_SIZE = 500
SUBSCRIBER_QUEUE_MAX = 64
HEARTBEAT_SSE = ": heartbeat\n\n"


@dataclass
class JobEvent:
    type: str
    job_id: int | None = None
    payload: dict[str, Any] = field(default_factory=dict)
    event_id: int | None = None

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
        self._next_id = 0
        self._ring: deque[tuple[int, str]] = deque(maxlen=RING_SIZE)

    def _assign_id(self, event: JobEvent) -> JobEvent:
        self._next_id += 1
        event.event_id = self._next_id
        self._ring.append((event.event_id, event.to_sse()))
        return event

    def replay_after(self, last_id: int) -> list[str]:
        if last_id < 0:
            return []
        return [line for eid, line in self._ring if eid > last_id]

    def snapshot_sse(self, job: dict[str, Any] | None) -> str:
        ev = JobEvent("snapshot", job_id=job.get("id") if job else None, payload={"job": job})
        ev = self._assign_id(ev)
        return ev.to_sse()

    async def subscribe(
        self, *, replay_after: int = 0, heartbeat_s: float | None = None
    ) -> AsyncIterator[str]:
        """Yield SSE lines; emits a comment heartbeat after ``heartbeat_s`` of silence.

        The timeout must wrap ``queue.get()`` here, not the generator's ``__anext__``:
        cancelling ``__anext__`` closes the generator and ends the stream.
        """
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
