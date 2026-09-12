"""Delete expired idempotency keys. For operators who prefer a cron over the
in-request opportunistic sweep in main.py (POST /events already sweeps
probabilistically, so this is optional)."""
import os
import time

import psycopg

IDEMPOTENCY_KEY_TTL_SECONDS = 7 * 86400


def main() -> None:
    cutoff = int(time.time()) - IDEMPOTENCY_KEY_TTL_SECONDS
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM idempotency_keys WHERE created_at < %s", (cutoff,))
        print(f"deleted {cur.rowcount} expired idempotency key(s)")


if __name__ == "__main__":
    main()
