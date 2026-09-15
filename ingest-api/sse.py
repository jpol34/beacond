"""In-process pub/sub for the live-updating web UI (`GET /ui/stream`).

`POST /events` (`ingest_events` in `main.py`) runs as a sync def in FastAPI's
threadpool, but SSE subscribers are serviced by the event loop via
`asyncio.Queue`. `Broadcaster.publish()` bridges the two with
`loop.call_soon_threadsafe()` so a threadpool worker can hand an event to the
loop without blocking on it.
"""

import asyncio
import contextlib
import logging

logger = logging.getLogger(__name__)

# Bounds memory if a subscriber's consumer (a slow/stalled SSE connection)
# falls behind -- publish() must never block, so a full queue drops its
# oldest entry rather than backing up the publisher.
QUEUE_MAXSIZE = 100


class Broadcaster:
    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._subscribers: set[asyncio.Queue] = set()

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Set at app startup, from within the running event loop."""
        self._loop = loop

    def subscribe(self, maxsize: int = QUEUE_MAXSIZE) -> asyncio.Queue:
        """Register a new subscriber queue. Call from the event loop thread."""
        q: asyncio.Queue = asyncio.Queue(maxsize=maxsize)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        """Call from the event loop thread (e.g. an SSE handler's `finally`)."""
        self._subscribers.discard(q)

    def publish(self, event_type: str, data: object) -> None:
        """Enqueue an event for delivery to every current subscriber.

        Safe to call from any thread (this is how `ingest_events()`, running
        in FastAPI's threadpool, reaches subscribers serviced by the event
        loop) and from the loop thread itself. Never blocks. A no-op before
        `bind_loop()` has run.
        """
        loop = self._loop
        if loop is None:
            return
        loop.call_soon_threadsafe(self._dispatch, event_type, data)

    def _dispatch(self, event_type: str, data: object) -> None:
        """Runs on the event loop. Drops the oldest entry on a full queue
        rather than blocking -- a slow subscriber must never stall delivery
        to everyone else or back up the publisher.
        """
        for q in list(self._subscribers):
            if q.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    q.get_nowait()
            try:
                q.put_nowait((event_type, data))
            except asyncio.QueueFull:
                logger.warning("SSE subscriber queue still full after eviction; dropping event")


broadcaster = Broadcaster()
