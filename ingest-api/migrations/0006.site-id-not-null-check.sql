-- depends: 0005.site-id-columns

UPDATE raw_events SET site_id = 1
WHERE site_id IS NULL;
UPDATE sightings SET site_id = 1
WHERE site_id IS NULL;
UPDATE idempotency_keys SET site_id = 1
WHERE site_id IS NULL;

ALTER TABLE raw_events
ADD CONSTRAINT raw_events_site_id_not_null
CHECK (site_id IS NOT NULL) NOT VALID;
ALTER TABLE sightings
ADD CONSTRAINT sightings_site_id_not_null
CHECK (site_id IS NOT NULL) NOT VALID;
ALTER TABLE idempotency_keys
ADD CONSTRAINT idempotency_keys_site_id_not_null
CHECK (site_id IS NOT NULL) NOT VALID;
