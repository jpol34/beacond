-- depends: 0007.site-id-set-not-null

CREATE UNIQUE INDEX IF NOT EXISTS sightings_site_id_identifier_key
ON sightings (site_id, identifier);

CREATE UNIQUE INDEX IF NOT EXISTS idempotency_keys_site_id_key
ON idempotency_keys (site_id, idempotency_key);

CREATE INDEX IF NOT EXISTS idx_idempotency_created_at
ON idempotency_keys (created_at);
