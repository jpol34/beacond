ALTER TABLE idempotency_keys ALTER COLUMN site_id DROP NOT NULL;
ALTER TABLE sightings ALTER COLUMN site_id DROP NOT NULL;
ALTER TABLE raw_events ALTER COLUMN site_id DROP NOT NULL;

ALTER TABLE idempotency_keys
ADD CONSTRAINT idempotency_keys_site_id_not_null
CHECK (site_id IS NOT NULL) NOT VALID;
ALTER TABLE sightings
ADD CONSTRAINT sightings_site_id_not_null
CHECK (site_id IS NOT NULL) NOT VALID;
ALTER TABLE raw_events
ADD CONSTRAINT raw_events_site_id_not_null
CHECK (site_id IS NOT NULL) NOT VALID;

ALTER TABLE idempotency_keys
DROP CONSTRAINT idempotency_keys_site_id_fkey;
ALTER TABLE idempotency_keys
ADD CONSTRAINT idempotency_keys_site_id_fkey
FOREIGN KEY (site_id) REFERENCES sites (id) NOT VALID;

ALTER TABLE sightings DROP CONSTRAINT sightings_site_id_fkey;
ALTER TABLE sightings
ADD CONSTRAINT sightings_site_id_fkey
FOREIGN KEY (site_id) REFERENCES sites (id) NOT VALID;

ALTER TABLE raw_events DROP CONSTRAINT raw_events_site_id_fkey;
ALTER TABLE raw_events
ADD CONSTRAINT raw_events_site_id_fkey
FOREIGN KEY (site_id) REFERENCES sites (id) NOT VALID;
