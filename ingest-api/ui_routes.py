"""HTTP endpoints for the session-authenticated web UI (see ui_auth.py)."""

from datetime import UTC, datetime

import ui_auth
from fastapi import APIRouter, Depends
from psycopg.rows import dict_row

router = APIRouter(prefix="/ui", tags=["ui"])


@router.get("/stats")
def ui_stats(_: None = Depends(ui_auth.require_ui_session)):
    # Deferred import: main.py imports this module to register its router,
    # so importing main at module scope here would be circular.
    import main

    now = int(datetime.now(UTC).timestamp())
    day_ago = now - 86400

    with main.get_conn() as conn, conn.cursor(row_factory=dict_row) as cur:
        by_site = main._compute_stats_by_site(cur, day_ago)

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
