-- depends: 0008.composite-unique-indexes

ALTER TABLE sightings DROP CONSTRAINT sightings_pkey;
ALTER TABLE sightings
ADD CONSTRAINT sightings_pkey
PRIMARY KEY USING INDEX sightings_site_id_identifier_key;

ALTER TABLE idempotency_keys DROP CONSTRAINT idempotency_keys_pkey;
ALTER TABLE idempotency_keys
ADD CONSTRAINT idempotency_keys_pkey
PRIMARY KEY USING INDEX idempotency_keys_site_id_key;
