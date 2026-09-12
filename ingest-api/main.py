import hmac
import json
import logging
import os
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Literal

import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field, field_validator
from vendor import lookup_vendor

logger = logging.getLogger(__name__)

DATABASE_URL = os.environ["DATABASE_URL"]
# Admin key: read + write, for the project owner's own querying/dashboard use.
INGEST_API_KEY = os.environ["INGEST_API_KEY"]
# Collector key: write-only, meant for the Pi's .env. Physical compromise of the
# outdoor-mounted collector then only allows writing fake events, not reading
# the full history of everything ever logged at the property.
INGEST_COLLECTOR_KEY = os.environ["INGEST_COLLECTOR_KEY"]

MAX_EXTRA_BYTES = 4096
MAX_BATCH_SIZE = 500

pool = ConnectionPool(DATABASE_URL, min_size=1, max_size=10, open=False)

app = FastAPI(title="rf-presence-collector ingest API")


@contextmanager
def get_conn():
    with pool.connection() as conn:
        yield conn


@app.on_event("startup")
def on_startup():
    pool.open()


@app.on_event("shutdown")
def on_shutdown():
    pool.close()


def _matches(candidate: str | None, expected: str) -> bool:
    # A missing/empty candidate must never match, even if `expected` is itself
    # somehow empty (e.g. a blank env var) -- otherwise an unauthenticated
    # request with no x-api-key header at all would pass.
    if not candidate:
        return False
    return hmac.compare_digest(candidate.encode(), expected.encode())


def require_write_key(x_api_key: str | None = Header(default=None)):
    """Accepts either the admin key or the write-only collector key."""
    if not (_matches(x_api_key, INGEST_API_KEY) or _matches(x_api_key, INGEST_COLLECTOR_KEY)):
        raise HTTPException(status_code=401, detail="invalid api key")


def require_read_key(x_api_key: str | None = Header(default=None)):
    """Accepts only the admin key -- the collector key cannot read data back."""
    if not _matches(x_api_key, INGEST_API_KEY):
        raise HTTPException(status_code=401, detail="invalid api key")


class Event(BaseModel):
    ts: int | None = None
    source_type: Literal["wifi", "ble", "tpms"]
    identifier: str
    rssi: int | None = None
    extra: dict | None = None

    @field_validator("extra")
    @classmethod
    def _bound_extra_size(cls, v: dict | None) -> dict | None:
        if v is not None and len(json.dumps(v)) > MAX_EXTRA_BYTES:
            raise ValueError(f"extra must serialize to at most {MAX_EXTRA_BYTES} bytes")
        return v


class EventBatch(BaseModel):
    events: list[Event] = Field(max_length=MAX_BATCH_SIZE)
    # Optional client-generated key identifying this batch. A client that
    # retries a send (e.g. after a timeout) should reuse the same key so a
    # retried batch isn't ingested twice; a fresh batch should get a fresh key.
    idempotency_key: str | None = Field(default=None, max_length=128)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/events", dependencies=[Depends(require_write_key)])
def ingest_events(batch: EventBatch):
    now = int(datetime.now(UTC).timestamp())
    key = batch.idempotency_key

    with get_conn() as conn, conn.cursor(row_factory=dict_row) as cur:
        if key:
            cur.execute(
                "SELECT response FROM idempotency_keys WHERE idempotency_key = %s", (key,)
            )
            existing = cur.fetchone()
            if existing:
                # A prior request with this key already committed -- return its
                # result instead of re-ingesting (e.g. the client retried after
                # a timeout but the original request actually succeeded).
                return existing["response"]

        try:
            for idx, e in enumerate(batch.events):  # noqa: B007 -- idx used in except below
                ts = e.ts or now
                cur.execute(
                    "INSERT INTO raw_events (ts, source_type, identifier, rssi, extra) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (ts, e.source_type, e.identifier, e.rssi, json.dumps(e.extra or {})),
                )
                vendor = lookup_vendor(e.identifier) if e.source_type in ("wifi", "ble") else None
                cur.execute(
                    """
                    INSERT INTO sightings
                        (identifier, source_type, first_seen, last_seen, count, vendor)
                    VALUES (%s, %s, %s, %s, 1, %s)
                    ON CONFLICT (identifier) DO UPDATE SET
                        last_seen = GREATEST(sightings.last_seen, EXCLUDED.last_seen),
                        first_seen = LEAST(sightings.first_seen, EXCLUDED.first_seen),
                        count = sightings.count + 1,
                        vendor = COALESCE(EXCLUDED.vendor, sightings.vendor)
                    """,
                    (e.identifier, e.source_type, ts, ts, vendor),
                )
        except psycopg.Error as exc:
            # The connection pool's `with conn:` context already rolls back the
            # whole transaction on an unhandled exception -- no event from this
            # batch is persisted, not just the one that failed.
            logger.exception("Failed to ingest event at index %d in batch", idx)
            raise HTTPException(
                status_code=422,
                detail=f"failed to ingest event at index {idx}: {exc}",
            ) from exc

        response = {"ingested": len(batch.events)}
        if key:
            cur.execute(
                "INSERT INTO idempotency_keys (idempotency_key, created_at, response) "
                "VALUES (%s, %s, %s) ON CONFLICT (idempotency_key) DO NOTHING",
                (key, now, json.dumps(response)),
            )
    return response


@app.get("/sightings", dependencies=[Depends(require_read_key)])
def list_sightings(source_type: str | None = None, limit: int = 200):
    query = "SELECT identifier, source_type, first_seen, last_seen, count, vendor FROM sightings"
    params: tuple = ()
    if source_type:
        query += " WHERE source_type = %s"
        params = (source_type,)
    query += " ORDER BY last_seen DESC LIMIT %s"
    params = params + (limit,)
    with get_conn() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(query, params)
        rows = cur.fetchall()
    return rows


@app.get("/stats", dependencies=[Depends(require_read_key)])
def stats():
    now = int(datetime.now(UTC).timestamp())
    day_ago = now - 86400
    with get_conn() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT COUNT(*) AS total FROM sightings")
        total_devices = cur.fetchone()["total"]

        cur.execute(
            "SELECT source_type, COUNT(*) AS device_count FROM sightings GROUP BY source_type"
        )
        devices_by_type = cur.fetchall()

        cur.execute(
            "SELECT COUNT(*) AS total FROM raw_events WHERE ts >= %s", (day_ago,)
        )
        events_last_24h = cur.fetchone()["total"]

        cur.execute(
            "SELECT COUNT(DISTINCT identifier) AS total FROM raw_events WHERE ts >= %s",
            (day_ago,),
        )
        unique_devices_last_24h = cur.fetchone()["total"]

    return {
        "total_devices": total_devices,
        "devices_by_type": devices_by_type,
        "events_last_24h": events_last_24h,
        "unique_devices_last_24h": unique_devices_last_24h,
    }


@app.get("/events", dependencies=[Depends(require_read_key)])
def list_events(source_type: str | None = None, limit: int = 200):
    query = "SELECT id, ts, source_type, identifier, rssi, extra FROM raw_events"
    params: tuple = ()
    if source_type:
        query += " WHERE source_type = %s"
        params = (source_type,)
    query += " ORDER BY ts DESC LIMIT %s"
    params = params + (limit,)
    with get_conn() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(query, params)
        rows = cur.fetchall()
    return rows
