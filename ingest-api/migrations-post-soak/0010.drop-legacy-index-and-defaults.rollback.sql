ALTER TABLE idempotency_keys ALTER COLUMN site_id SET DEFAULT 1;
ALTER TABLE sightings ALTER COLUMN site_id SET DEFAULT 1;
ALTER TABLE raw_events ALTER COLUMN site_id SET DEFAULT 1;

CREATE INDEX IF NOT EXISTS idx_events_identifier ON raw_events (identifier);
