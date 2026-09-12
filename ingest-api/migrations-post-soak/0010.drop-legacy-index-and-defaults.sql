-- depends: 0009.promote-composite-primary-keys

DROP INDEX IF EXISTS idx_events_identifier;

ALTER TABLE raw_events ALTER COLUMN site_id DROP DEFAULT;
ALTER TABLE sightings ALTER COLUMN site_id DROP DEFAULT;
ALTER TABLE idempotency_keys ALTER COLUMN site_id DROP DEFAULT;
