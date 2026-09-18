import asyncio
import hashlib
import hmac
import json
import logging
import os
import random
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

import psycopg
import sse
import ui_auth
import ui_routes
from api_key_hash import hash_key
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field, StringConstraints, field_validator
from query_helpers import InvalidSortField, build_list_query
from starlette.middleware.sessions import SessionMiddleware
from vendor import is_locally_administered, lookup_vendor

logger = logging.getLogger(__name__)

DATABASE_URL = os.environ["DATABASE_URL"]
# Legacy env-var keys: transitional. If set, a request bearing one of these
# resolves to a site-scoped `default` context (never all-sites) so today's
# behavior and response shapes are unaffected. Both are now optional --
# once an operator has moved to `manage_keys.py`-issued keys for everything,
# they can be unset and this fallback stops applying (removed in PR6).
INGEST_API_KEY = os.environ.get("INGEST_API_KEY")
INGEST_COLLECTOR_KEY = os.environ.get("INGEST_COLLECTOR_KEY")

MAX_EXTRA_BYTES = 4096
MAX_BATCH_SIZE = 500

# source_type is an open-ended category name (not a fixed wifi/ble/tpms enum)
# so new rtl_433-derived types don't require a code change -- just a
# reasonable format/length sanity check. Must match the CHECK constraint on
# source_types.code in ingest-api/migrations/0001.initial-schema.sql.
SOURCE_TYPE_PATTERN = r"^[a-z0-9_]+$"
SOURCE_TYPE_MAX_LENGTH = 32
SourceType = Annotated[
    str, StringConstraints(pattern=SOURCE_TYPE_PATTERN, max_length=SOURCE_TYPE_MAX_LENGTH)
]

# Keys an incoming event's `extra` dict may carry that have a dedicated column
# on raw_events. Popped out of `extra` before insert; anything else stays in
# `extra` as-is.
PROMOTED_EXTRA_FIELDS: dict[str, str] = {
    "pressure_kPa": "pressure_kpa",
    "temperature_C": "temperature_c",
    "humidity": "humidity",
    "battery_ok": "battery_ok",
    "channel": "channel",
    "manuf": "manuf_raw",
    "name": "ap_name",
}

# GET /ui/sightings and GET /ui/events (session-gated history browsing).
# Maps the public `?sort=` param name to the qualified column it resolves to
# post-join, so the API's sort-field contract stays stable independent of
# which table a field physically lives on.
UI_HISTORY_DEFAULT_LIMIT = 50
UI_HISTORY_MAX_LIMIT = 500
UI_SIGHTINGS_SORT_FIELDS = {
    "identifier": "devices.identifier",
    "source_type": "devices.source_type",
    "first_seen": "sightings.first_seen",
    "last_seen": "sightings.last_seen",
    "count": "sightings.count",
    "vendor": "devices.vendor",
}
UI_EVENTS_SORT_FIELDS = {
    "id": "raw_events.id",
    "ts": "raw_events.ts",
    "source_type": "devices.source_type",
    "identifier": "devices.identifier",
    "rssi": "raw_events.rssi",
}

# How long an api_keys row's resolved permissions are trusted before being
# re-read from the DB. Bounds per-request DB round-trips against the
# connection pool's max_size=10; caps revocation latency at this value,
# which is acceptable for this threat model (a single-maintainer deployment,
# not a multi-tenant SaaS with an SLA on key revocation).
AUTH_CACHE_TTL_SECONDS = 30
# `last_used_at` is an audit trail, not something read on any hot path --
# writing it on every request would double the write load for no benefit,
# so it's only refreshed at most this often per key.
LAST_USED_THROTTLE_SECONDS = 300
IDEMPOTENCY_KEY_TTL_SECONDS = 7 * 86400
# Fraction of POST /events requests that also sweep expired idempotency
# keys, so no separate cron is required for a typical deployment (an
# operator who prefers a cron can use cleanup.py instead).
IDEMPOTENCY_SWEEP_PROBABILITY = 0.01

pool = ConnectionPool(DATABASE_URL, min_size=1, max_size=10, open=False)

app = FastAPI(title="rf-presence-collector ingest API")

# Browser-session auth for the human-facing web UI (separate from the
# x-api-key/AuthContext system above -- see ui_auth.py).
app.add_middleware(
    SessionMiddleware,
    secret_key=os.environ["UI_SESSION_SECRET"],
    session_cookie="beacond_ui_session",
    max_age=60 * 60 * 24 * 30,  # 30 days
    same_site="lax",
    https_only=os.environ.get("UI_COOKIE_SECURE", "true") == "true",
)
app.include_router(ui_auth.router)
app.include_router(ui_routes.router)


@contextmanager
def get_conn():
    with pool.connection() as conn:
        yield conn


@app.on_event("startup")
def on_startup():
    pool.open()
    sse.broadcaster.bind_loop(asyncio.get_running_loop())


@app.on_event("shutdown")
def on_shutdown():
    pool.close()


@dataclass(frozen=True)
class AuthContext:
    site_id: int | None  # None means an all-sites key
    site_slug: str | None
    can_read: bool
    can_write: bool
    label: str


_auth_cache: dict[str, tuple[float, AuthContext | None]] = {}
_last_used_write_at: dict[str, float] = {}
_cache_lock = threading.Lock()

# A fixed dummy hash to compare against on any lookup miss, so a request
# with an unrecognized key takes the same code path (one compare_digest
# call) as one with a recognized-but-wrong key -- avoiding a timing
# difference between "no such key" and "key exists but doesn't match".
_DUMMY_HASH = hashlib.sha256(b"dummy").hexdigest()


def _dummy_compare() -> None:
    hmac.compare_digest(_DUMMY_HASH, _DUMMY_HASH[::-1])


def _legacy_fallback(x_api_key: str) -> AuthContext | None:
    matches_admin = INGEST_API_KEY is not None and hmac.compare_digest(
        x_api_key.encode(), INGEST_API_KEY.encode()
    )
    matches_collector = INGEST_COLLECTOR_KEY is not None and hmac.compare_digest(
        x_api_key.encode(), INGEST_COLLECTOR_KEY.encode()
    )
    if not (matches_admin or matches_collector):
        return None

    logger.warning(
        "request authenticated via legacy env-var API key -- migrate to "
        "manage_keys.py-issued keys (see `key import-env`); this fallback "
        "will be removed"
    )
    with get_conn() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute("SELECT id, slug FROM sites WHERE slug = 'default'")
        site = cur.fetchone()
    if site is None:
        return None
    return AuthContext(
        site_id=site["id"],
        site_slug=site["slug"],
        can_read=matches_admin,
        can_write=True,
        label="legacy-admin" if matches_admin else "legacy-collector",
    )


def _touch_last_used(key_hash: str, last_used_at: int | None) -> None:
    now_ts = int(time.time())
    if last_used_at is not None and now_ts - last_used_at < LAST_USED_THROTTLE_SECONDS:
        return
    with _cache_lock:
        last_write = _last_used_write_at.get(key_hash, 0)
        if now_ts - last_write < LAST_USED_THROTTLE_SECONDS:
            return
        _last_used_write_at[key_hash] = now_ts
    try:
        with get_conn() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE api_keys SET last_used_at = %s WHERE key_hash = %s",
                (now_ts, key_hash),
            )
    except psycopg.Error:
        # An audit-trail write failing should never break the request it
        # rode in on, but it should be visible -- silently swallowing this
        # would let key-usage auditing quietly go stale.
        logger.warning("failed to update last_used_at for an api key", exc_info=True)


def _resolve_api_key(x_api_key: str | None) -> AuthContext | None:
    if not x_api_key:
        _dummy_compare()
        return None

    key_hash = hash_key(x_api_key)
    now = time.monotonic()
    cached = _auth_cache.get(key_hash)
    if cached is not None and now - cached[0] < AUTH_CACHE_TTL_SECONDS:
        return cached[1]

    with get_conn() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            "SELECT ak.site_id, s.slug AS site_slug, ak.can_read, ak.can_write, "
            "ak.key_label, ak.last_used_at "
            "FROM api_keys ak LEFT JOIN sites s ON s.id = ak.site_id "
            "WHERE ak.key_hash = %s AND ak.revoked_at IS NULL",
            (key_hash,),
        )
        row = cur.fetchone()

    if row is None:
        ctx = _legacy_fallback(x_api_key)
    else:
        ctx = AuthContext(
            site_id=row["site_id"],
            site_slug=row["site_slug"],
            can_read=row["can_read"],
            can_write=row["can_write"],
            label=row["key_label"],
        )
        _touch_last_used(key_hash, row["last_used_at"])

    with _cache_lock:
        _auth_cache[key_hash] = (now, ctx)
    return ctx


def require_write_key(x_api_key: str | None = Header(default=None)) -> AuthContext:
    ctx = _resolve_api_key(x_api_key)
    if ctx is None:
        raise HTTPException(status_code=401, detail="invalid api key")
    # Unconditional, even though the `api_keys` CHECK constraint also
    # enforces "no site means read-only" -- a write path should never rely
    # on a single layer of defense against writing data with no site owner.
    if ctx.site_id is None:
        raise HTTPException(status_code=400, detail="all-sites keys cannot write")
    if not ctx.can_write:
        raise HTTPException(status_code=401, detail="key is read-only")
    return ctx


def require_read_key(x_api_key: str | None = Header(default=None)) -> AuthContext:
    ctx = _resolve_api_key(x_api_key)
    if ctx is None:
        raise HTTPException(status_code=401, detail="invalid api key")
    if not ctx.can_read:
        raise HTTPException(status_code=401, detail="key cannot read")
    return ctx


class Event(BaseModel):
    ts: int | None = None
    source_type: SourceType
    identifier: str
    rssi: int | None = None
    extra: dict | None = None

    @field_validator("extra")
    @classmethod
    def _bound_extra_size(cls, v: dict | None) -> dict | None:
        if v is not None and len(json.dumps(v)) > MAX_EXTRA_BYTES:
            raise ValueError(f"extra must serialize to at most {MAX_EXTRA_BYTES} bytes")
        return v


def _extract_promoted_fields(extra: dict) -> tuple[dict, dict]:
    """Split `extra` into (promoted column values, remaining extra)."""
    remaining = dict(extra)
    columns: dict[str, object] = {}
    for json_key, column in PROMOTED_EXTRA_FIELDS.items():
        if json_key in remaining:
            columns[column] = remaining.pop(json_key)
    return columns, remaining


class EventBatch(BaseModel):
    events: list[Event] = Field(max_length=MAX_BATCH_SIZE)
    # Optional client-generated key identifying this batch. A client that
    # retries a send (e.g. after a timeout) should reuse the same key so a
    # retried batch isn't ingested twice; a fresh batch should get a fresh key.
    idempotency_key: str | None = Field(default=None, max_length=128)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/me")
def me(auth: AuthContext = Depends(require_read_key)):
    return {
        "site": auth.site_slug,
        "label": auth.label,
        "can_read": auth.can_read,
        "can_write": auth.can_write,
    }


@app.post("/events")
def ingest_events(batch: EventBatch, auth: AuthContext = Depends(require_write_key)):
    now = int(datetime.now(UTC).timestamp())
    key = batch.idempotency_key
    site_id = auth.site_id

    with get_conn() as conn, conn.cursor(row_factory=dict_row) as cur:
        if key:
            cur.execute(
                "SELECT response FROM idempotency_keys "
                "WHERE site_id = %s AND idempotency_key = %s",
                (site_id, key),
            )
            existing = cur.fetchone()
            if existing:
                # A prior request with this key already committed -- return its
                # result instead of re-ingesting (e.g. the client retried after
                # a timeout but the original request actually succeeded).
                return existing["response"]

        upserted_rows: list[dict] = []
        try:
            for idx, e in enumerate(batch.events):  # noqa: B007 -- idx used in except below
                ts = e.ts or now
                promoted, remaining_extra = _extract_promoted_fields(e.extra or {})

                cur.execute(
                    "INSERT INTO source_types (code) VALUES (%s) ON CONFLICT DO NOTHING",
                    (e.source_type,),
                )

                vendor = lookup_vendor(e.identifier) if e.source_type in ("wifi", "ble") else None
                is_randomized = (
                    is_locally_administered(e.identifier)
                    if e.source_type in ("wifi", "ble")
                    else None
                )
                cur.execute(
                    """
                    INSERT INTO devices (identifier, source_type, vendor, is_randomized, site_id)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (site_id, identifier) DO UPDATE SET
                        vendor = COALESCE(EXCLUDED.vendor, devices.vendor)
                    RETURNING id
                    """,
                    (e.identifier, e.source_type, vendor, is_randomized, site_id),
                )
                device_id = cur.fetchone()["id"]

                cur.execute(
                    """
                    INSERT INTO raw_events
                        (ts, device_id, rssi, pressure_kpa, temperature_c, humidity,
                         battery_ok, channel, manuf_raw, ap_name, extra, site_id)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        ts,
                        device_id,
                        e.rssi,
                        promoted.get("pressure_kpa"),
                        promoted.get("temperature_c"),
                        promoted.get("humidity"),
                        promoted.get("battery_ok"),
                        promoted.get("channel"),
                        promoted.get("manuf_raw"),
                        promoted.get("ap_name"),
                        json.dumps(remaining_extra),
                        site_id,
                    ),
                )

                cur.execute(
                    """
                    INSERT INTO sightings (device_id, site_id, first_seen, last_seen, count)
                    VALUES (%s, %s, %s, %s, 1)
                    ON CONFLICT (device_id) DO UPDATE SET
                        last_seen = GREATEST(sightings.last_seen, EXCLUDED.last_seen),
                        first_seen = LEAST(sightings.first_seen, EXCLUDED.first_seen),
                        count = sightings.count + 1
                    RETURNING first_seen, last_seen, count, (xmax = 0) AS is_new
                    """,
                    (device_id, site_id, ts, ts),
                )
                row = cur.fetchone()
                row["identifier"] = e.identifier
                row["source_type"] = e.source_type
                row["vendor"] = vendor
                row["site_id"] = site_id
                upserted_rows.append(row)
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
                "INSERT INTO idempotency_keys (idempotency_key, created_at, response, site_id) "
                "VALUES (%s, %s, %s, %s) "
                "ON CONFLICT (site_id, idempotency_key) DO NOTHING",
                (key, now, json.dumps(response), site_id),
            )
        if random.random() < IDEMPOTENCY_SWEEP_PROBABILITY:
            cutoff = now - IDEMPOTENCY_KEY_TTL_SECONDS
            cur.execute("DELETE FROM idempotency_keys WHERE created_at < %s", (cutoff,))

        # Live-UI push. Best-effort: a broadcast failure must never break the
        # HTTP response above, which is why this comes last and is fully
        # wrapped -- everything the response contract depends on has already
        # been computed.
        try:
            for row in upserted_rows:
                sse.broadcaster.publish("sighting", {**row, "site": auth.site_slug})

            stats_payload = ui_routes.aggregate_stats(_compute_stats_by_site(cur, now - 86400))
            stats_payload["site"] = auth.site_slug
            sse.broadcaster.publish("stats", stats_payload)

            minute_start = now - (now % 60)
            cur.execute(
                "SELECT (raw_events.ts - (raw_events.ts %% 60)) AS bucket, "
                "devices.source_type, COUNT(*) AS count "
                "FROM raw_events JOIN devices ON devices.id = raw_events.device_id "
                "WHERE raw_events.site_id = %s AND raw_events.ts >= %s "
                "GROUP BY bucket, devices.source_type ORDER BY bucket",
                (site_id, minute_start),
            )
            sse.broadcaster.publish(
                "activity_bucket", {"site": auth.site_slug, "buckets": cur.fetchall()}
            )
        except Exception:
            logger.exception("SSE broadcast failed")
    return response


def _check_site_filter(auth: AuthContext, site: str | None) -> None:
    if auth.site_id is not None and site is not None and site != auth.site_slug:
        raise HTTPException(
            status_code=400,
            detail="this key is scoped to one site and cannot filter by another",
        )


def _scoped_list_query(
    *,
    base_table: str,
    from_clause: str,
    columns: str,
    auth: AuthContext,
    site: str | None,
    source_type: str | None,
    order_by: str,
    limit: int,
) -> tuple[str, list]:
    conditions: list[str] = []
    params: list = []

    if auth.site_id is not None:
        query = f"SELECT {columns} FROM {from_clause}"
        conditions.append(f"{base_table}.site_id = %s")
        params.append(auth.site_id)
    else:
        # Only an all-sites key's query needs the join to label rows -- a
        # site-scoped key already knows its own slug, so that hot
        # ORDER BY ... LIMIT path shouldn't pay for a join it doesn't need.
        query = (
            f"SELECT {columns}, sites.slug AS site FROM {from_clause} "
            f"JOIN sites ON sites.id = {base_table}.site_id"
        )
        if site:
            conditions.append("sites.slug = %s")
            params.append(site)

    if source_type:
        conditions.append("devices.source_type = %s")
        params.append(source_type)

    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += f" ORDER BY {order_by} LIMIT %s"
    params.append(limit)
    return query, params


@app.get("/sightings")
def list_sightings(
    source_type: str | None = None,
    limit: int = 200,
    site: str | None = None,
    auth: AuthContext = Depends(require_read_key),
):
    _check_site_filter(auth, site)
    query, params = _scoped_list_query(
        base_table="sightings",
        from_clause="sightings JOIN devices ON devices.id = sightings.device_id",
        columns="devices.identifier, devices.source_type, sightings.first_seen, "
        "sightings.last_seen, sightings.count, devices.vendor",
        auth=auth,
        site=site,
        source_type=source_type,
        order_by="sightings.last_seen DESC",
        limit=limit,
    )

    with get_conn() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(query, params)
        rows = cur.fetchall()

    if auth.site_id is not None:
        for row in rows:
            row["site"] = auth.site_slug
    return rows


@app.get("/events")
def list_events(
    source_type: str | None = None,
    limit: int = 200,
    site: str | None = None,
    auth: AuthContext = Depends(require_read_key),
):
    _check_site_filter(auth, site)
    query, params = _scoped_list_query(
        base_table="raw_events",
        from_clause="raw_events JOIN devices ON devices.id = raw_events.device_id",
        columns="raw_events.id, raw_events.ts, devices.source_type, devices.identifier, "
        "raw_events.rssi, raw_events.extra",
        auth=auth,
        site=site,
        source_type=source_type,
        order_by="raw_events.ts DESC",
        limit=limit,
    )

    with get_conn() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(query, params)
        rows = cur.fetchall()

    if auth.site_id is not None:
        for row in rows:
            row["site"] = auth.site_slug
    return rows


def _run_ui_history_query(
    *,
    table: str,
    columns: str,
    conditions: list[tuple[str, object]],
    sort: str,
    dir: str,
    sort_columns: dict[str, str],
    limit: int,
    offset: int,
) -> dict:
    if sort not in sort_columns:
        raise HTTPException(status_code=400, detail=f"invalid sort field: {sort}")
    try:
        rows_query, rows_params, count_query, count_params = build_list_query(
            table=table,
            columns=columns,
            conditions=conditions,
            sort=sort_columns[sort],
            dir=dir,
            allowed_sort_fields=frozenset(sort_columns.values()),
            limit=max(1, min(limit, UI_HISTORY_MAX_LIMIT)),
            offset=max(0, offset),
        )
    except InvalidSortField as exc:
        raise HTTPException(status_code=400, detail=f"invalid sort field: {exc}") from exc

    with get_conn() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(rows_query, rows_params)
        rows = cur.fetchall()
        cur.execute(count_query, count_params)
        total = cur.fetchone()["total"]

    return {"rows": rows, "total": total}


@app.get("/ui/sightings", dependencies=[Depends(ui_auth.require_ui_session)])
def ui_list_sightings(
    identifier: str | None = None,
    vendor: str | None = None,
    source_type: str | None = None,
    first_seen_from: int | None = None,
    first_seen_to: int | None = None,
    last_seen_from: int | None = None,
    last_seen_to: int | None = None,
    sort: str = "last_seen",
    dir: str = "desc",
    limit: int = UI_HISTORY_DEFAULT_LIMIT,
    offset: int = 0,
):
    conditions: list[tuple[str, object]] = []
    if identifier:
        conditions.append(("devices.identifier ILIKE %s", f"%{identifier}%"))
    if vendor:
        conditions.append(("devices.vendor ILIKE %s", f"%{vendor}%"))
    if source_type:
        conditions.append(("devices.source_type = %s", source_type))
    if first_seen_from is not None:
        conditions.append(("sightings.first_seen >= %s", first_seen_from))
    if first_seen_to is not None:
        conditions.append(("sightings.first_seen <= %s", first_seen_to))
    if last_seen_from is not None:
        conditions.append(("sightings.last_seen >= %s", last_seen_from))
    if last_seen_to is not None:
        conditions.append(("sightings.last_seen <= %s", last_seen_to))

    return _run_ui_history_query(
        table="sightings JOIN devices ON devices.id = sightings.device_id",
        columns="devices.identifier, devices.source_type, sightings.first_seen, "
        "sightings.last_seen, sightings.count, devices.vendor",
        conditions=conditions,
        sort=sort,
        dir=dir,
        sort_columns=UI_SIGHTINGS_SORT_FIELDS,
        limit=limit,
        offset=offset,
    )


@app.get("/ui/events", dependencies=[Depends(ui_auth.require_ui_session)])
def ui_list_events(
    identifier: str | None = None,
    source_type: str | None = None,
    ts_from: int | None = None,
    ts_to: int | None = None,
    sort: str = "ts",
    dir: str = "desc",
    limit: int = UI_HISTORY_DEFAULT_LIMIT,
    offset: int = 0,
):
    conditions: list[tuple[str, object]] = []
    if identifier:
        conditions.append(("devices.identifier ILIKE %s", f"%{identifier}%"))
    if source_type:
        conditions.append(("devices.source_type = %s", source_type))
    if ts_from is not None:
        conditions.append(("raw_events.ts >= %s", ts_from))
    if ts_to is not None:
        conditions.append(("raw_events.ts <= %s", ts_to))

    return _run_ui_history_query(
        table="raw_events JOIN devices ON devices.id = raw_events.device_id",
        columns="raw_events.id, raw_events.ts, devices.source_type, devices.identifier, "
        "raw_events.rssi, raw_events.extra",
        conditions=conditions,
        sort=sort,
        dir=dir,
        sort_columns=UI_EVENTS_SORT_FIELDS,
        limit=limit,
        offset=offset,
    )


def _compute_stats_by_site(cur, day_ago: int) -> dict[int, dict]:
    cur.execute("SELECT id, slug FROM sites")
    by_site = {
        row["id"]: {
            "site": row["slug"],
            "total_devices": 0,
            "devices_by_type": [],
            "events_last_24h": 0,
            "unique_devices_last_24h": 0,
        }
        for row in cur.fetchall()
    }

    cur.execute("SELECT site_id, COUNT(*) AS total FROM sightings GROUP BY site_id")
    for row in cur.fetchall():
        if row["site_id"] in by_site:
            by_site[row["site_id"]]["total_devices"] = row["total"]

    cur.execute(
        "SELECT sightings.site_id, devices.source_type, COUNT(*) AS device_count "
        "FROM sightings JOIN devices ON devices.id = sightings.device_id "
        "GROUP BY sightings.site_id, devices.source_type"
    )
    for row in cur.fetchall():
        if row["site_id"] in by_site:
            by_site[row["site_id"]]["devices_by_type"].append(
                {"source_type": row["source_type"], "device_count": row["device_count"]}
            )

    cur.execute(
        "SELECT site_id, COUNT(*) AS total FROM raw_events WHERE ts >= %s GROUP BY site_id",
        (day_ago,),
    )
    for row in cur.fetchall():
        if row["site_id"] in by_site:
            by_site[row["site_id"]]["events_last_24h"] = row["total"]

    cur.execute(
        "SELECT site_id, COUNT(DISTINCT device_id) AS total FROM raw_events "
        "WHERE ts >= %s GROUP BY site_id",
        (day_ago,),
    )
    for row in cur.fetchall():
        if row["site_id"] in by_site:
            by_site[row["site_id"]]["unique_devices_last_24h"] = row["total"]

    return by_site


@app.get("/stats")
def stats(site: str | None = None, auth: AuthContext = Depends(require_read_key)):
    now = int(datetime.now(UTC).timestamp())
    day_ago = now - 86400

    with get_conn() as conn, conn.cursor(row_factory=dict_row) as cur:
        by_site = _compute_stats_by_site(cur, day_ago)

    if auth.site_id is not None:
        result = by_site.get(auth.site_id, {}).copy()
        result.setdefault("site", auth.site_slug)
        return result

    if site:
        for entry in by_site.values():
            if entry["site"] == site:
                return entry
        raise HTTPException(status_code=404, detail=f"no such site: {site!r}")

    return {"sites": list(by_site.values())}


# Serves the built frontend (see ingest-api/frontend/). Gated on the dist
# directory existing so `pytest` runs without a built frontend don't crash --
# registered last so it can never shadow an API route above, or a future
# `/ui/*` route.
_FRONTEND_DIST = os.path.join(os.path.dirname(__file__), "frontend", "dist")

if os.path.isdir(_FRONTEND_DIST):
    _assets_dir = os.path.join(_FRONTEND_DIST, "assets")
    app.mount("/assets", StaticFiles(directory=_assets_dir), name="assets")

    @app.get("/{full_path:path}")
    def spa_fallback(full_path: str) -> FileResponse:
        return FileResponse(os.path.join(_FRONTEND_DIST, "index.html"))
