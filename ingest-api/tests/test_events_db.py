import sse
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
def test_post_events_accepts_non_enum_source_type(client):
    # source_type is open-ended (any reasonably-formatted lowercase category),
    # not restricted to the original wifi/ble/tpms enum -- new rtl_433-derived
    # categories like "rf" must be accepted without a code/schema change.
    resp = client.post(
        "/events",
        json={"events": [{"source_type": "rf", "identifier": "weather1"}]},
        headers=WRITE_HEADERS,
    )
    assert resp.status_code == 200
    assert resp.json() == {"ingested": 1}

    sightings = client.get("/sightings", headers=READ_HEADERS).json()
    assert len(sightings) == 1
    assert sightings[0]["source_type"] == "rf"
    assert sightings[0]["identifier"] == "weather1"


@requires_db
def test_post_events_rejects_invalid_source_type_format(client):
    resp = client.post(
        "/events",
        json={"events": [{"source_type": "BOGUS", "identifier": "11:22:33:44:55:66"}]},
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


@requires_db
def test_post_events_publishes_sse_events(client, monkeypatch):
    # Proves the wiring -- that ingest_events() calls the broadcaster with
    # the expected event types and payload shapes -- without needing a bound
    # event loop or a live stream (see test_sse.py for Broadcaster's own
    # unit tests, and its docstring for why this repo doesn't build true
    # end-to-end async test infra for this).
    published = []
    monkeypatch.setattr(
        sse.broadcaster,
        "publish",
        lambda event_type, data: published.append((event_type, data)),
    )

    resp = client.post(
        "/events",
        json={"events": [{"source_type": "wifi", "identifier": "dd:dd:dd:dd:dd:dd"}]},
        headers=WRITE_HEADERS,
    )
    assert resp.status_code == 200
    assert resp.json() == {"ingested": 1}

    event_types = [event_type for event_type, _ in published]
    assert event_types == ["sighting", "stats", "activity_bucket"]

    _, sighting_data = published[0]
    assert sighting_data["identifier"] == "dd:dd:dd:dd:dd:dd"
    assert sighting_data["source_type"] == "wifi"
    assert sighting_data["is_new"] is True
    assert sighting_data["site"] == "default"

    _, stats_data = published[1]
    assert stats_data["total_devices"] == 1
    assert stats_data["site"] == "default"

    _, activity_data = published[2]
    assert activity_data["site"] == "default"
    assert "buckets" in activity_data


@requires_db
def test_post_events_response_unaffected_by_broadcast_failure(client, monkeypatch):
    # A broadcast failure is swallowed -- it must never break the response
    # contract this route is protected against changing.
    def _raise(event_type, data):
        raise RuntimeError("boom")

    monkeypatch.setattr(sse.broadcaster, "publish", _raise)

    resp = client.post(
        "/events",
        json={"events": [{"source_type": "wifi", "identifier": "ee:ee:ee:ee:ee:ee"}]},
        headers=WRITE_HEADERS,
    )
    assert resp.status_code == 200
    assert resp.json() == {"ingested": 1}
