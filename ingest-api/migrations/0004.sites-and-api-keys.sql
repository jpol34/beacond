-- depends: 0003.idempotency-keys

CREATE TABLE IF NOT EXISTS sites (
    id BIGSERIAL PRIMARY KEY,
    slug TEXT UNIQUE NOT NULL,
    display_name TEXT NOT NULL,
    created_at BIGINT NOT NULL
);

INSERT INTO sites (id, slug, display_name, created_at)
VALUES (1, 'default', 'Default', extract(EPOCH FROM now())::BIGINT)
ON CONFLICT (slug) DO NOTHING;

SELECT setval(
    pg_get_serial_sequence('sites', 'id'),
    (SELECT max(id) FROM sites)
);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM sites WHERE id = 1 AND slug = 'default'
    ) THEN
        RAISE EXCEPTION
            'site id=1 is not slug=default -- refusing to continue, '
            'later migrations assume id=1 is the default site';
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS api_keys (
    id BIGSERIAL PRIMARY KEY,
    site_id BIGINT REFERENCES sites (id),
    key_hash TEXT UNIQUE NOT NULL,
    key_prefix TEXT UNIQUE NOT NULL,
    key_label TEXT NOT NULL,
    can_read BOOLEAN NOT NULL DEFAULT TRUE,
    can_write BOOLEAN NOT NULL DEFAULT FALSE,
    created_at BIGINT NOT NULL,
    revoked_at BIGINT,
    last_used_at BIGINT,
    CHECK (site_id IS NOT NULL OR (can_read AND NOT can_write))
);
