import json
import os
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel

DATABASE_URL = os.environ["DATABASE_URL"]
INGEST_API_KEY = os.environ["INGEST_API_KEY"]

pool = ConnectionPool(DATABASE_URL, min_size=1, max_size=10, open=False)

app = FastAPI(title="rf-presence-collector ingest API")


@contextmanager
def get_conn():
    with pool.connection() as conn:
        yield conn


def init_db():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS raw_events (
                id BIGSERIAL PRIMARY KEY,
                ts BIGINT NOT NULL,
                source_type TEXT NOT NULL,
                identifier TEXT NOT NULL,
                rssi INTEGER,
                extra JSONB
            );
            CREATE INDEX IF NOT EXISTS idx_events_identifier ON raw_events(identifier);
            CREATE INDEX IF NOT EXISTS idx_events_ts ON raw_events(ts);

            CREATE TABLE IF NOT EXISTS sightings (
                identifier TEXT PRIMARY KEY,
                source_type TEXT NOT NULL,
                first_seen BIGINT,
                last_seen BIGINT,
                count BIGINT DEFAULT 0,
                vendor TEXT
            );
            """
        )


@app.on_event("startup")
def on_startup():
    pool.open()
    init_db()


@app.on_event("shutdown")
def on_shutdown():
    pool.close()


def check_api_key(x_api_key: Optional[str] = Header(default=None)):
    if x_api_key != INGEST_API_KEY:
        raise HTTPException(status_code=401, detail="invalid api key")


class Event(BaseModel):
    ts: Optional[int] = None
    source_type: str  # 'wifi' | 'ble' | 'tpms'
    identifier: str
    rssi: Optional[int] = None
    extra: Optional[dict] = None


class EventBatch(BaseModel):
    events: list[Event]


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/events", dependencies=[Depends(check_api_key)])
def ingest_events(batch: EventBatch):
    now = int(datetime.now(timezone.utc).timestamp())
    with get_conn() as conn, conn.cursor() as cur:
        for e in batch.events:
            ts = e.ts or now
            cur.execute(
                "INSERT INTO raw_events (ts, source_type, identifier, rssi, extra) "
                "VALUES (%s, %s, %s, %s, %s)",
                (ts, e.source_type, e.identifier, e.rssi, json.dumps(e.extra or {})),
            )
            cur.execute(
                """
                INSERT INTO sightings (identifier, source_type, first_seen, last_seen, count)
                VALUES (%s, %s, %s, %s, 1)
                ON CONFLICT (identifier) DO UPDATE SET
                    last_seen = GREATEST(sightings.last_seen, EXCLUDED.last_seen),
                    first_seen = LEAST(sightings.first_seen, EXCLUDED.first_seen),
                    count = sightings.count + 1
                """,
                (e.identifier, e.source_type, ts, ts),
            )
    return {"ingested": len(batch.events)}


@app.get("/sightings", dependencies=[Depends(check_api_key)])
def list_sightings(source_type: Optional[str] = None, limit: int = 200):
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


@app.get("/events", dependencies=[Depends(check_api_key)])
def list_events(source_type: Optional[str] = None, limit: int = 200):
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
