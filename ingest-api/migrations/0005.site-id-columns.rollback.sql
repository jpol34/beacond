DROP INDEX IF EXISTS idx_sightings_site_id_last_seen;
DROP INDEX IF EXISTS idx_events_site_id_identifier;
DROP INDEX IF EXISTS idx_events_site_id_ts;

ALTER TABLE idempotency_keys DROP CONSTRAINT idempotency_keys_site_id_fkey;
ALTER TABLE sightings DROP CONSTRAINT sightings_site_id_fkey;
ALTER TABLE raw_events DROP CONSTRAINT raw_events_site_id_fkey;

ALTER TABLE idempotency_keys DROP COLUMN IF EXISTS site_id;
ALTER TABLE sightings DROP COLUMN IF EXISTS site_id;
ALTER TABLE raw_events DROP COLUMN IF EXISTS site_id;
