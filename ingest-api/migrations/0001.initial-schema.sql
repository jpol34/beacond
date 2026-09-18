-- depends:

CREATE TABLE sites (
    id BIGSERIAL PRIMARY KEY,
    slug TEXT UNIQUE NOT NULL,
    display_name TEXT NOT NULL,
    created_at BIGINT NOT NULL
);

INSERT INTO sites (slug, display_name, created_at)
VALUES ('default', 'Default', extract(EPOCH FROM now())::BIGINT);

-- source_type is an open-ended category name (wifi/ble, or any rtl_433
-- decoder name), registered here on first use rather than pre-declared, so a
-- new rtl_433 decoder type never requires a migration.
CREATE TABLE source_types (
    code TEXT PRIMARY KEY CHECK (code ~ '^[a-z0-9_]+$' AND length(code) <= 32),
    description TEXT
);

-- One row per identifier (MAC address or TPMS sensor id) ever seen at a site.
CREATE TABLE devices (
    id BIGSERIAL PRIMARY KEY,
    identifier TEXT NOT NULL,
    source_type TEXT NOT NULL REFERENCES source_types (code),
    vendor TEXT,
    is_randomized BOOLEAN,
    site_id BIGINT NOT NULL REFERENCES sites (id),
    UNIQUE (site_id, identifier)
);

CREATE INDEX idx_devices_site_id_source_type ON devices (site_id, source_type);

-- Append-only ingest log. pressure_kpa/temperature_c/humidity/battery_ok
-- (TPMS) and channel/manuf_raw/ap_name (Kismet) are the fields queried often
-- enough to warrant a real column; anything else a decoder reports lives in
-- `extra`.
CREATE TABLE raw_events (
    id BIGSERIAL PRIMARY KEY,
    ts BIGINT NOT NULL,
    device_id BIGINT NOT NULL REFERENCES devices (id),
    rssi INTEGER,
    pressure_kpa NUMERIC,
    temperature_c NUMERIC,
    humidity NUMERIC,
    battery_ok BOOLEAN,
    channel TEXT,
    manuf_raw TEXT,
    ap_name TEXT,
    extra JSONB,
    site_id BIGINT NOT NULL REFERENCES sites (id)
);

CREATE INDEX idx_raw_events_ts_brin ON raw_events USING brin (ts);
CREATE INDEX idx_raw_events_site_id_ts ON raw_events (site_id, ts DESC);
CREATE INDEX idx_raw_events_device_id ON raw_events (device_id);
CREATE INDEX idx_raw_events_pressure_kpa
ON raw_events (pressure_kpa) WHERE pressure_kpa IS NOT NULL;
CREATE INDEX idx_raw_events_temperature_c
ON raw_events (temperature_c) WHERE temperature_c IS NOT NULL;
CREATE INDEX idx_raw_events_extra_gin
ON raw_events USING gin (extra jsonb_path_ops);

-- Per-device rollup, incrementally upserted on every ingested event.
CREATE TABLE sightings (
    device_id BIGINT PRIMARY KEY REFERENCES devices (id),
    site_id BIGINT NOT NULL REFERENCES sites (id),
    first_seen BIGINT NOT NULL,
    last_seen BIGINT NOT NULL,
    count BIGINT NOT NULL DEFAULT 0
);

CREATE INDEX idx_sightings_site_id_last_seen
ON sightings (site_id, last_seen DESC);

CREATE TABLE api_keys (
    id BIGSERIAL PRIMARY KEY,
    site_id BIGINT REFERENCES sites (id),
    key_hash TEXT UNIQUE NOT NULL,
    key_prefix TEXT UNIQUE NOT NULL,
    key_label TEXT NOT NULL,
    can_read BOOLEAN NOT NULL DEFAULT TRUE,
    can_write BOOLEAN NOT NULL DEFAULT FALSE,
    created_at BIGINT NOT NULL,
    revoked_at BIGINT,
    last_used_at BIGINT,
    CHECK (site_id IS NOT NULL OR (can_read AND NOT can_write))
);

CREATE TABLE idempotency_keys (
    id BIGSERIAL PRIMARY KEY,
    site_id BIGINT NOT NULL REFERENCES sites (id),
    idempotency_key TEXT NOT NULL,
    created_at BIGINT NOT NULL,
    response JSONB NOT NULL,
    UNIQUE (site_id, idempotency_key)
);

CREATE INDEX idx_idempotency_created_at ON idempotency_keys (created_at);
