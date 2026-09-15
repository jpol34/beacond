ALTER TABLE raw_events
DROP CONSTRAINT raw_events_source_type_check;

ALTER TABLE raw_events
ADD CONSTRAINT raw_events_source_type_check
CHECK (source_type IN ('wifi', 'ble', 'tpms'));

ALTER TABLE sightings
DROP CONSTRAINT sightings_source_type_check;

ALTER TABLE sightings
ADD CONSTRAINT sightings_source_type_check
CHECK (source_type IN ('wifi', 'ble', 'tpms'));
