-- depends: 0006.site-id-not-null-check

ALTER TABLE raw_events
VALIDATE CONSTRAINT raw_events_site_id_fkey;
ALTER TABLE sightings
VALIDATE CONSTRAINT sightings_site_id_fkey;
ALTER TABLE idempotency_keys
VALIDATE CONSTRAINT idempotency_keys_site_id_fkey;

ALTER TABLE raw_events
VALIDATE CONSTRAINT raw_events_site_id_not_null;
ALTER TABLE sightings
VALIDATE CONSTRAINT sightings_site_id_not_null;
ALTER TABLE idempotency_keys
VALIDATE CONSTRAINT idempotency_keys_site_id_not_null;

ALTER TABLE raw_events ALTER COLUMN site_id SET NOT NULL;
ALTER TABLE sightings ALTER COLUMN site_id SET NOT NULL;
ALTER TABLE idempotency_keys ALTER COLUMN site_id SET NOT NULL;

ALTER TABLE raw_events
DROP CONSTRAINT raw_events_site_id_not_null;
ALTER TABLE sightings
DROP CONSTRAINT sightings_site_id_not_null;
ALTER TABLE idempotency_keys
DROP CONSTRAINT idempotency_keys_site_id_not_null;
