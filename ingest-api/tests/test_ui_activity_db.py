import time

from conftest import requires_db

WRITE_HEADERS = {"x-api-key": "collector-test-key"}


def _login(client):
    response = client.post("/ui/login", json={"password": "ui-test-password"})
    assert response.status_code == 200


@requires_db
def test_ui_activity_requires_a_session(client):
    response = client.get("/ui/activity")
    assert response.status_code == 401


@requires_db
def test_ui_activity_returns_empty_window_with_no_events(client):
    _login(client)

    response = client.get("/ui/activity")
    assert response.status_code == 200
    assert response.json() == {"buckets": []}


@requires_db
def test_ui_activity_reflects_seeded_events_bucketed_and_grouped(client):
    now = int(time.time())
    minute_start = now - (now % 60)

    client.post(
        "/events",
        json={
            "events": [
                {"source_type": "wifi", "identifier": "aa:aa:aa:aa:aa:aa", "ts": minute_start},
                {"source_type": "wifi", "identifier": "bb:bb:bb:bb:bb:bb", "ts": minute_start + 5},
                {"source_type": "ble", "identifier": "cc:cc:cc:cc:cc:cc", "ts": minute_start + 10},
            ]
        },
        headers=WRITE_HEADERS,
    )

    _login(client)

    response = client.get("/ui/activity")
    assert response.status_code == 200
    buckets = response.json()["buckets"]

    by_key = {(b["bucket"], b["source_type"]): b["count"] for b in buckets}
    assert by_key == {
        (minute_start, "wifi"): 2,
        (minute_start, "ble"): 1,
    }
    # Ordered by bucket, ascending.
    assert [b["bucket"] for b in buckets] == sorted(b["bucket"] for b in buckets)


@requires_db
def test_ui_activity_excludes_events_outside_the_60_minute_window(client):
    now = int(time.time())
    stale_ts = now - 3600 - 120  # well outside the 60-minute window

    client.post(
        "/events",
        json={
            "events": [
                {"source_type": "wifi", "identifier": "dd:dd:dd:dd:dd:dd", "ts": stale_ts},
            ]
        },
        headers=WRITE_HEADERS,
    )

    _login(client)

    response = client.get("/ui/activity")
    assert response.status_code == 200
    assert response.json() == {"buckets": []}
