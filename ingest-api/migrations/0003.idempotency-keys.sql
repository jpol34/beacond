-- depends: 0002.source-type-check

CREATE TABLE IF NOT EXISTS idempotency_keys (
    idempotency_key TEXT PRIMARY KEY,
    created_at BIGINT NOT NULL,
    response JSONB NOT NULL
);
