-- depends: 0008.composite-unique-indexes

-- Removes known test/fixture identifiers that leaked into production data,
-- traced to collector/fixtures/kismet_sample.json, collector/fixtures/
-- rtl433_sample.jsonl, and manual verification POSTs made directly against
-- the production API during development.
DELETE FROM raw_events
WHERE (source_type, identifier) IN (
    ('wifi', 'AA:BB:CC:11:22:33'),
    ('ble', '11:22:33:AA:BB:CC'),
    ('tpms', '3893394341'),
    ('tpms', '3893394342'),
    ('wifi', 'de:ad:be:ef:00:01'),
    ('wifi', 'de:ad:be:ef:00:99')
);

DELETE FROM sightings
WHERE (source_type, identifier) IN (
    ('wifi', 'AA:BB:CC:11:22:33'),
    ('ble', '11:22:33:AA:BB:CC'),
    ('tpms', '3893394341'),
    ('tpms', '3893394342'),
    ('wifi', 'de:ad:be:ef:00:01'),
    ('wifi', 'de:ad:be:ef:00:99')
);
