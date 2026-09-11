-- depends:

CREATE TABLE IF NOT EXISTS raw_events (
    id BIGSERIAL PRIMARY KEY,
    ts BIGINT NOT NULL,
    source_type TEXT NOT NULL,
    identifier TEXT NOT NULL,
    rssi INTEGER,
    extra JSONB
);

CREATE INDEX IF NOT EXISTS idx_events_identifier ON raw_events (identifier);
CREATE INDEX IF NOT EXISTS idx_events_ts ON raw_events (ts);

CREATE TABLE IF NOT EXISTS sightings (
    identifier TEXT PRIMARY KEY,
    source_type TEXT NOT NULL,
    first_seen BIGINT,
    last_seen BIGINT,
    count BIGINT DEFAULT 0,
    vendor TEXT
);
