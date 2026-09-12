-- depends: 0004.sites-and-api-keys

ALTER TABLE raw_events ADD COLUMN IF NOT EXISTS site_id BIGINT DEFAULT 1;
ALTER TABLE sightings ADD COLUMN IF NOT EXISTS site_id BIGINT DEFAULT 1;
ALTER TABLE idempotency_keys ADD COLUMN IF NOT EXISTS site_id BIGINT DEFAULT 1;

ALTER TABLE raw_events
ADD CONSTRAINT raw_events_site_id_fkey
FOREIGN KEY (site_id) REFERENCES sites (id) NOT VALID;
ALTER TABLE sightings
ADD CONSTRAINT sightings_site_id_fkey
FOREIGN KEY (site_id) REFERENCES sites (id) NOT VALID;
ALTER TABLE idempotency_keys
ADD CONSTRAINT idempotency_keys_site_id_fkey
FOREIGN KEY (site_id) REFERENCES sites (id) NOT VALID;

CREATE INDEX IF NOT EXISTS idx_events_site_id_ts
ON raw_events (site_id, ts DESC);
CREATE INDEX IF NOT EXISTS idx_events_site_id_identifier
ON raw_events (site_id, identifier);
CREATE INDEX IF NOT EXISTS idx_sightings_site_id_last_seen
ON sightings (site_id, last_seen DESC);
