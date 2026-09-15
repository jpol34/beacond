"""HTTP endpoints for the session-authenticated web UI (see ui_auth.py)."""

import asyncio
import json
from datetime import UTC, datetime

import sse
import ui_auth
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from psycopg.rows import dict_row

router = APIRouter(prefix="/ui", tags=["ui"])

# Sent to a stream subscriber when no event has arrived in this long, so
# Railway's proxy (which idles out silent connections) never sees one go
# quiet.
STREAM_HEARTBEAT_SECONDS = 15


def aggregate_stats(by_site: dict) -> dict:
    """Collapse a `main._compute_stats_by_site()` result into one
    all-sites total -- the shape both `GET /ui/stats` and the SSE `stats`
    event return.
    """
    device_counts: dict[str, int] = {}
    result = {
        "total_devices": 0,
        "devices_by_type": [],
        "events_last_24h": 0,
        "unique_devices_last_24h": 0,
    }
    for entry in by_site.values():
        result["total_devices"] += entry["total_devices"]
        result["events_last_24h"] += entry["events_last_24h"]
        result["unique_devices_last_24h"] += entry["unique_devices_last_24h"]
        for item in entry["devices_by_type"]:
            device_counts[item["source_type"]] = (
                device_counts.get(item["source_type"], 0) + item["device_count"]
            )

    result["devices_by_type"] = [
        {"source_type": source_type, "device_count": count}
        for source_type, count in device_counts.items()
    ]
    return result


@router.get("/stats")
def ui_stats(_: None = Depends(ui_auth.require_ui_session)):
    # Deferred import: main.py imports this module to register its router,
    # so importing main at module scope here would be circular.
    import main

    now = int(datetime.now(UTC).timestamp())
    day_ago = now - 86400

    with main.get_conn() as conn, conn.cursor(row_factory=dict_row) as cur:
        by_site = main._compute_stats_by_site(cur, day_ago)

    return aggregate_stats(by_site)


@router.get("/stream")
async def ui_stream(request: Request, _: None = Depends(ui_auth.require_ui_session)):
    async def event_gen():
        queue = sse.broadcaster.subscribe()
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event_type, data = await asyncio.wait_for(
                        queue.get(), timeout=STREAM_HEARTBEAT_SECONDS
                    )
                    yield f"event: {event_type}\ndata: {json.dumps(data, default=str)}\n\n"
                except TimeoutError:
                    yield ": heartbeat\n\n"
        finally:
            sse.broadcaster.unsubscribe(queue)

    return StreamingResponse(event_gen(), media_type="text/event-stream")
