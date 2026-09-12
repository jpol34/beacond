-- depends: 0001.initial-schema

ALTER TABLE raw_events
ADD CONSTRAINT raw_events_source_type_check
CHECK (source_type IN ('wifi', 'ble', 'tpms'));

ALTER TABLE sightings
ADD CONSTRAINT sightings_source_type_check
CHECK (source_type IN ('wifi', 'ble', 'tpms'));
