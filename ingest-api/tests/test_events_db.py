from conftest import requires_db

WRITE_HEADERS = {"x-api-key": "collector-test-key"}
READ_HEADERS = {"x-api-key": "admin-test-key"}


@requires_db
def test_post_events_happy_path(client):
    resp = client.post(
        "/events",
        json={"events": [{"source_type": "wifi", "identifier": "11:22:33:44:55:66"}]},
        headers=WRITE_HEADERS,
    )
    assert resp.status_code == 200
    assert resp.json() == {"ingested": 1}

    sightings = client.get("/sightings", headers=READ_HEADERS).json()
    assert len(sightings) == 1
    assert sightings[0]["identifier"] == "11:22:33:44:55:66"
    assert sightings[0]["count"] == 1


@requires_db
def test_post_events_rejects_invalid_source_type(client):
    resp = client.post(
        "/events",
        json={"events": [{"source_type": "bogus", "identifier": "11:22:33:44:55:66"}]},
        headers=WRITE_HEADERS,
    )
    assert resp.status_code == 422

    # Nothing should have been persisted.
    assert client.get("/sightings", headers=READ_HEADERS).json() == []


@requires_db
def test_post_events_idempotency_key_prevents_double_count(client):
    payload = {
        "idempotency_key": "test-batch-1",
        "events": [{"source_type": "wifi", "identifier": "aa:aa:aa:aa:aa:aa"}],
    }
    first = client.post("/events", json=payload, headers=WRITE_HEADERS)
    second = client.post("/events", json=payload, headers=WRITE_HEADERS)
    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()

    sightings = client.get("/sightings", headers=READ_HEADERS).json()
    assert len(sightings) == 1
    assert sightings[0]["count"] == 1


@requires_db
def test_post_events_without_idempotency_key_is_not_deduped(client):
    payload = {"events": [{"source_type": "wifi", "identifier": "bb:bb:bb:bb:bb:bb"}]}
    client.post("/events", json=payload, headers=WRITE_HEADERS)
    client.post("/events", json=payload, headers=WRITE_HEADERS)

    sightings = client.get("/sightings", headers=READ_HEADERS).json()
    assert sightings[0]["count"] == 2


@requires_db
def test_get_stats(client):
    client.post(
        "/events",
        json={"events": [{"source_type": "tpms", "identifier": "sensor-1"}]},
        headers=WRITE_HEADERS,
    )
    stats = client.get("/stats", headers=READ_HEADERS).json()
    assert stats["total_devices"] == 1
    assert stats["events_last_24h"] == 1
    assert stats["unique_devices_last_24h"] == 1


@requires_db
def test_get_events(client):
    client.post(
        "/events",
        json={"events": [{"source_type": "ble", "identifier": "cc:cc:cc:cc:cc:cc"}]},
        headers=WRITE_HEADERS,
    )
    events = client.get("/events", headers=READ_HEADERS).json()
    assert len(events) == 1
    assert events[0]["identifier"] == "cc:cc:cc:cc:cc:cc"

    filtered = client.get("/events?source_type=wifi", headers=READ_HEADERS).json()
    assert filtered == []
