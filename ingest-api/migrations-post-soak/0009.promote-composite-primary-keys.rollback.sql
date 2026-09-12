-- One-way door once real multi-site data exists: if two sites share an
-- identifier or idempotency key, restoring the single-column primary key
-- below will fail (or silently collide rows) -- this rollback is only safe
-- on a single-site dataset.

ALTER TABLE idempotency_keys DROP CONSTRAINT idempotency_keys_pkey;
CREATE UNIQUE INDEX idempotency_keys_site_id_key
ON idempotency_keys (site_id, idempotency_key);
ALTER TABLE idempotency_keys
ADD CONSTRAINT idempotency_keys_pkey PRIMARY KEY (idempotency_key);

ALTER TABLE sightings DROP CONSTRAINT sightings_pkey;
CREATE UNIQUE INDEX sightings_site_id_identifier_key
ON sightings (site_id, identifier);
ALTER TABLE sightings
ADD CONSTRAINT sightings_pkey PRIMARY KEY (identifier);
