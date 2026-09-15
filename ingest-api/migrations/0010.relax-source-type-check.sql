-- depends: 0009.delete-fixture-test-data

ALTER TABLE raw_events
DROP CONSTRAINT raw_events_source_type_check;

ALTER TABLE raw_events
ADD CONSTRAINT raw_events_source_type_check
CHECK (source_type ~ '^[a-z0-9_]+$' AND length(source_type) <= 32);

ALTER TABLE sightings
DROP CONSTRAINT sightings_source_type_check;

ALTER TABLE sightings
ADD CONSTRAINT sightings_source_type_check
CHECK (source_type ~ '^[a-z0-9_]+$' AND length(source_type) <= 32);
