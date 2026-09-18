import functools
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

os.environ.setdefault("DATABASE_URL", "postgresql://u:p@localhost:5432/db")
os.environ.setdefault("INGEST_API_KEY", "admin-test-key")
os.environ.setdefault("INGEST_COLLECTOR_KEY", "collector-test-key")
os.environ.setdefault("UI_PASSWORD", "ui-test-password")
os.environ.setdefault("UI_SESSION_SECRET", "ui-test-session-secret")
os.environ.setdefault("UI_COOKIE_SECURE", "false")

import main
import psycopg
import pytest
from fastapi.testclient import TestClient
from migrate import _psycopg3_url
from yoyo import get_backend, read_migrations

MIGRATIONS_DIR = os.path.join(os.path.dirname(__file__), "..", "migrations")


@functools.lru_cache(maxsize=1)
def _db_available() -> bool:
    try:
        with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=2):
            return True
    except psycopg.OperationalError:
        return False


requires_db = pytest.mark.skipif(
    not _db_available(),
    reason="no reachable Postgres at DATABASE_URL -- run `docker compose up postgres` "
    "or point DATABASE_URL at a running instance to run DB-backed tests",
)


@pytest.fixture(scope="session", autouse=True)
def _migrated_db():
    if not _db_available():
        yield
        return
    backend = get_backend(_psycopg3_url(os.environ["DATABASE_URL"]))
    migrations = read_migrations(MIGRATIONS_DIR)
    with backend.lock():
        backend.apply_migrations(backend.to_apply(migrations))
    # The connection pool is a module-level singleton that psycopg_pool refuses
    # to reopen once closed, so it's opened once for the whole test session
    # here rather than per-test via TestClient's startup/shutdown lifecycle.
    main.pool.open()
    yield
    main.pool.close()


@pytest.fixture(autouse=True)
def _clean_tables():
    if not _db_available():
        yield
        return
    yield
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute(
            "TRUNCATE raw_events, sightings, devices, source_types, "
            "idempotency_keys, api_keys"
        )
        cur.execute("DELETE FROM sites WHERE slug <> 'default'")


@pytest.fixture(autouse=True)
def _reset_auth_cache():
    # Auth resolution is cached in-process for AUTH_CACHE_TTL_SECONDS -- a
    # test that revokes a key or changes its permissions mid-test would
    # otherwise see stale results for up to that long.
    main._auth_cache.clear()
    main._last_used_write_at.clear()
    yield


@pytest.fixture()
def client():
    # Not used as a context manager: that would trigger the app's
    # startup/shutdown events, which would try to reopen the pool that
    # `_migrated_db` already opened for the session (psycopg_pool refuses to
    # reopen a closed pool).
    return TestClient(main.app)
