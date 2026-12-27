"""In-process SSE event bus: per-resource ring buffer + subscriber queues + heartbeat + terminal close.

Used by streaming features (e.g. the diagnostic report). Single-process only — fine for one worker;
a multi-worker deploy needs a Redis pub/sub backend (noted for /devops).

Ring buffers are LRU-bounded: a resource's buffer exists so a reconnect can replay a live stream, but a
finished or abandoned session's buffer (which holds the full report text) would otherwise sit in the dict
for the life of the process. Beyond _MAX_BUFFERED_RESOURCES the least-recently-emitted buffer is dropped;
a live session is always at the fresh end, so only long-dead sessions are evicted.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections import OrderedDict, deque
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger(__name__)

_BUFFER_SIZE = 100
_QUEUE_SIZE = 200
_MAX_BUFFERED_RESOURCES = 512  # bounds bus memory to a few MB; evicts only long-dead sessions
HEARTBEAT_SECONDS = 15.0


@dataclass
class Event:
    type: str
    resource_id: uuid.UUID
    payload: dict[str, Any]
    timestamp: datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))

    def to_sse(self) -> str:
        body = json.dumps({**self.payload, "resource_id": str(self.resource_id), "ts": self.timestamp.isoformat()})
        return f"event: {self.type}\ndata: {body}\n\n"


class EventBus:
    """Emit events for a resource id; subscribers replay the buffer then stream live events."""

    def __init__(self) -> None:
        self._buffers: OrderedDict[uuid.UUID, deque[Event]] = OrderedDict()
        self._subscribers: dict[uuid.UUID, list[asyncio.Queue[Event | None]]] = {}

    async def emit(self, resource_id: uuid.UUID, event_type: str, payload: dict[str, Any]) -> None:
        event = Event(type=event_type, resource_id=resource_id, payload=payload)
        buffer = self._buffers.get(resource_id)
        if buffer is None:
            buffer = self._buffers[resource_id] = deque(maxlen=_BUFFER_SIZE)
        else:
            self._buffers.move_to_end(resource_id)
        buffer.append(event)
        while len(self._buffers) > _MAX_BUFFERED_RESOURCES:
            self._buffers.popitem(last=False)  # least-recently-emitted: a dead session's leftover buffer
        for queue in self._subscribers.get(resource_id, []):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                logger.warning("SSE subscriber queue full for %s", resource_id)

    def subscribe(self, resource_id: uuid.UUID) -> asyncio.Queue[Event | None]:
        queue: asyncio.Queue[Event | None] = asyncio.Queue(maxsize=_QUEUE_SIZE)
        self._subscribers.setdefault(resource_id, []).append(queue)
        return queue

    def unsubscribe(self, resource_id: uuid.UUID, queue: asyncio.Queue[Event | None]) -> None:
        subs = self._subscribers.get(resource_id, [])
        if queue in subs:
            subs.remove(queue)
        if not subs:
            self._subscribers.pop(resource_id, None)

    def buffered(self, resource_id: uuid.UUID) -> list[Event]:
        return list(self._buffers.get(resource_id, ()))

    async def stream(self, resource_id: uuid.UUID, terminal_types: frozenset[str]) -> AsyncIterator[str]:
        """SSE generator: replay buffer, then live events with a heartbeat, closing on a terminal event."""
        for event in self.buffered(resource_id):
            yield event.to_sse()
        queue = self.subscribe(resource_id)
        try:
            while True:
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=HEARTBEAT_SECONDS)
                except asyncio.TimeoutError:
                    yield "event: ping\ndata: {}\n\n"
                    continue
                if event is None:
                    break
                yield event.to_sse()
                if event.type in terminal_types:
                    break
        finally:
            self.unsubscribe(resource_id, queue)


# Process-wide singleton.
event_bus = EventBus()
