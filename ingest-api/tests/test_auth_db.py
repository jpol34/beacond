import hashlib
import os
import secrets
import time

import main
import psycopg
import pytest
from conftest import requires_db
from fastapi import HTTPException

ADMIN_KEY = "admin-test-key"
COLLECTOR_KEY = "collector-test-key"


def _insert_key(*, site_id, can_read, can_write, label="test-key") -> str:
    full_key = f"bcn_test_{secrets.token_urlsafe(8)}"
    key_hash = hashlib.sha256(full_key.encode()).hexdigest()
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO api_keys "
            "(site_id, key_hash, key_prefix, key_label, can_read, can_write, created_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (site_id, key_hash, full_key[4:12], label, can_read, can_write, int(time.time())),
        )
    return full_key


def _default_site_id() -> int:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute("SELECT id FROM sites WHERE slug = 'default'")
        return cur.fetchone()[0]


# -- legacy env-var fallback (relocated from test_main.py; assertions kept in
# the same direction the legacy admin/collector keys always had) --


@requires_db
def test_require_write_key_accepts_admin_key():
    ctx = main.require_write_key(x_api_key=ADMIN_KEY)
    assert ctx.can_write is True
    assert ctx.site_slug == "default"


@requires_db
def test_require_write_key_accepts_collector_key():
    ctx = main.require_write_key(x_api_key=COLLECTOR_KEY)
    assert ctx.can_write is True


@requires_db
def test_require_write_key_rejects_wrong_key():
    with pytest.raises(HTTPException) as exc:
        main.require_write_key(x_api_key="wrong-key")
    assert exc.value.status_code == 401


@requires_db
def test_require_write_key_rejects_missing_key():
    with pytest.raises(HTTPException):
        main.require_write_key(x_api_key=None)


@requires_db
def test_require_read_key_accepts_admin_key():
    ctx = main.require_read_key(x_api_key=ADMIN_KEY)
    assert ctx.can_read is True


@requires_db
def test_require_read_key_rejects_collector_key():
    """The collector key is write-only -- a compromised Pi can't read history."""
    with pytest.raises(HTTPException) as exc:
        main.require_read_key(x_api_key=COLLECTOR_KEY)
    assert exc.value.status_code == 401


@requires_db
def test_blank_legacy_env_key_never_matches_a_presented_key(monkeypatch):
    """A blank/unset INGEST_API_KEY (present in the env but empty) must
    never be satisfiable by any presented key -- a missing/empty candidate
    is already rejected before this path is reached (see _resolve_api_key),
    but this locks in that a blank *secret* can't be satisfied either."""
    monkeypatch.setattr(main, "INGEST_API_KEY", "")
    with pytest.raises(HTTPException) as exc:
        main.require_read_key(x_api_key="some-nonempty-candidate")
    assert exc.value.status_code == 401


# -- DB-issued keys --


@requires_db
def test_db_issued_read_write_key_can_do_both():
    site_id = _default_site_id()
    key = _insert_key(site_id=site_id, can_read=True, can_write=True)
    assert main.require_read_key(x_api_key=key).site_id == site_id
    assert main.require_write_key(x_api_key=key).site_id == site_id


@requires_db
def test_db_issued_read_only_key_cannot_write():
    key = _insert_key(site_id=_default_site_id(), can_read=True, can_write=False)
    with pytest.raises(HTTPException) as exc:
        main.require_write_key(x_api_key=key)
    assert exc.value.status_code == 401


@requires_db
def test_all_sites_key_cannot_write():
    """The schema-level invariant: an all-sites key (site_id NULL) must
    never be able to write, even if can_write were somehow set -- checked
    unconditionally in require_write_key, not just via the DB CHECK."""
    key = _insert_key(site_id=None, can_read=True, can_write=False)
    with pytest.raises(HTTPException) as exc:
        main.require_write_key(x_api_key=key)
    assert exc.value.status_code == 400


@requires_db
def test_all_sites_key_can_read():
    key = _insert_key(site_id=None, can_read=True, can_write=False)
    ctx = main.require_read_key(x_api_key=key)
    assert ctx.site_id is None


@requires_db
def test_revoked_key_is_rejected():
    site_id = _default_site_id()
    key = _insert_key(site_id=site_id, can_read=True, can_write=True)
    assert main.require_read_key(x_api_key=key).site_id == site_id

    key_hash = hashlib.sha256(key.encode()).hexdigest()
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE api_keys SET revoked_at = %s WHERE key_hash = %s",
            (int(time.time()), key_hash),
        )
    main._auth_cache.clear()  # a revocation should be visible once the cache clears

    with pytest.raises(HTTPException) as exc:
        main.require_read_key(x_api_key=key)
    assert exc.value.status_code == 401


@requires_db
def test_auth_resolution_is_cached_between_calls():
    site_id = _default_site_id()
    key = _insert_key(site_id=site_id, can_read=True, can_write=True)
    main.require_read_key(x_api_key=key)

    key_hash = hashlib.sha256(key.encode()).hexdigest()
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute("UPDATE api_keys SET can_read = FALSE WHERE key_hash = %s", (key_hash,))

    # Without clearing the cache, the now-revoked-read permission is still
    # honored -- this is the documented ~30s revocation-latency tradeoff.
    ctx = main.require_read_key(x_api_key=key)
    assert ctx.can_read is True


@requires_db
def test_last_used_at_is_recorded():
    key = _insert_key(site_id=_default_site_id(), can_read=True, can_write=True)
    main.require_read_key(x_api_key=key)

    key_hash = hashlib.sha256(key.encode()).hexdigest()
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute("SELECT last_used_at FROM api_keys WHERE key_hash = %s", (key_hash,))
        assert cur.fetchone()[0] is not None


@requires_db
def test_get_me_reflects_key_permissions(client):
    key = _insert_key(site_id=_default_site_id(), can_read=True, can_write=False, label="ro-key")
    resp = client.get("/me", headers={"x-api-key": key})
    assert resp.status_code == 200
    body = resp.json()
    assert body == {"site": "default", "label": "ro-key", "can_read": True, "can_write": False}
