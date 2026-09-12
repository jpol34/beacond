import os
import time

import psycopg
import pytest
from conftest import requires_db

WRITE_HEADERS = {"x-api-key": "collector-test-key"}
READ_HEADERS = {"x-api-key": "admin-test-key"}


@pytest.fixture()
def second_site(client):
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO sites (slug, display_name, created_at) "
            "VALUES ('site-b', 'Site B', %s) RETURNING id",
            (int(time.time()),),
        )
        site_id = cur.fetchone()[0]

    def make_key(*, can_read, can_write, label):
        import hashlib
        import secrets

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

    write_key = make_key(can_read=False, can_write=True, label="site-b-write")
    read_key = make_key(can_read=True, can_write=False, label="site-b-read")
    yield {
        "id": site_id,
        "write_headers": {"x-api-key": write_key},
        "read_headers": {"x-api-key": read_key},
    }


@requires_db
def test_same_identifier_at_two_sites_produces_independent_sightings(client, second_site):
    payload = {"events": [{"source_type": "wifi", "identifier": "dd:dd:dd:dd:dd:dd"}]}

    client.post("/events", json=payload, headers=WRITE_HEADERS)
    client.post("/events", json=payload, headers=second_site["write_headers"])
    client.post("/events", json=payload, headers=second_site["write_headers"])

    default_sightings = client.get("/sightings", headers=READ_HEADERS).json()
    assert len(default_sightings) == 1
    assert default_sightings[0]["count"] == 1

    site_b_sightings = client.get("/sightings", headers=second_site["read_headers"]).json()
    assert len(site_b_sightings) == 1
    assert site_b_sightings[0]["count"] == 2


@requires_db
def test_read_key_cannot_see_other_sites_data(client, second_site):
    client.post(
        "/events",
        json={"events": [{"source_type": "ble", "identifier": "ee:ee:ee:ee:ee:ee"}]},
        headers=WRITE_HEADERS,
    )
    client.post(
        "/events",
        json={"events": [{"source_type": "ble", "identifier": "ff:ff:ff:ff:ff:ff"}]},
        headers=second_site["write_headers"],
    )

    default_events = client.get("/events", headers=READ_HEADERS).json()
    assert {e["identifier"] for e in default_events} == {"ee:ee:ee:ee:ee:ee"}

    site_b_events = client.get("/events", headers=second_site["read_headers"]).json()
    assert {e["identifier"] for e in site_b_events} == {"ff:ff:ff:ff:ff:ff"}


@requires_db
def test_stats_are_scoped_per_site(client, second_site):
    client.post(
        "/events",
        json={"events": [{"source_type": "tpms", "identifier": "sensor-a"}]},
        headers=WRITE_HEADERS,
    )
    client.post(
        "/events",
        json={"events": [{"source_type": "tpms", "identifier": "sensor-b1"}]},
        headers=second_site["write_headers"],
    )
    client.post(
        "/events",
        json={"events": [{"source_type": "tpms", "identifier": "sensor-b2"}]},
        headers=second_site["write_headers"],
    )

    default_stats = client.get("/stats", headers=READ_HEADERS).json()
    assert default_stats["total_devices"] == 1
    assert default_stats["site"] == "default"

    site_b_stats = client.get("/stats", headers=second_site["read_headers"]).json()
    assert site_b_stats["total_devices"] == 2
    assert site_b_stats["site"] == "site-b"


@requires_db
def test_idempotency_key_is_scoped_per_site(client, second_site):
    payload = {
        "idempotency_key": "shared-key-across-sites",
        "events": [{"source_type": "wifi", "identifier": "aa:bb:cc:dd:ee:ff"}],
    }
    first = client.post("/events", json=payload, headers=WRITE_HEADERS)
    second = client.post("/events", json=payload, headers=second_site["write_headers"])
    assert first.status_code == 200
    assert second.status_code == 200

    default_sightings = client.get("/sightings", headers=READ_HEADERS).json()
    site_b_sightings = client.get("/sightings", headers=second_site["read_headers"]).json()
    assert len(default_sightings) == 1
    assert len(site_b_sightings) == 1


@requires_db
def test_expired_idempotency_keys_are_swept(client):
    import main

    old_cutoff = int(time.time()) - main.IDEMPOTENCY_KEY_TTL_SECONDS - 100
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO idempotency_keys (idempotency_key, created_at, response, site_id) "
            "VALUES ('expired-key', %s, '{}', 1)",
            (old_cutoff,),
        )

    original = main.random.random
    main.random.random = lambda: 0.0  # force the sweep branch
    try:
        client.post(
            "/events",
            json={"events": [{"source_type": "wifi", "identifier": "11:11:11:11:11:11"}]},
            headers=WRITE_HEADERS,
        )
    finally:
        main.random.random = original

    with psycopg.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM idempotency_keys WHERE idempotency_key = 'expired-key'")
        assert cur.fetchone() is None
