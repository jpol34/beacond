from conftest import requires_db

WRITE_HEADERS = {"x-api-key": "collector-test-key"}


def _login(client):
    response = client.post("/ui/login", json={"password": "ui-test-password"})
    assert response.status_code == 200


@requires_db
def test_ui_stats_requires_a_session(client):
    response = client.get("/ui/stats")
    assert response.status_code == 401


@requires_db
def test_ui_stats_returns_aggregated_shape(client):
    _login(client)

    response = client.get("/ui/stats")
    assert response.status_code == 200
    body = response.json()
    assert set(body.keys()) == {
        "total_devices",
        "devices_by_type",
        "events_last_24h",
        "unique_devices_last_24h",
    }
    assert body["total_devices"] == 0
    assert body["devices_by_type"] == []
    assert body["events_last_24h"] == 0
    assert body["unique_devices_last_24h"] == 0


@requires_db
def test_ui_stats_reflects_seeded_events(client):
    client.post(
        "/events",
        json={
            "events": [
                {"source_type": "wifi", "identifier": "aa:aa:aa:aa:aa:aa"},
                {"source_type": "wifi", "identifier": "bb:bb:bb:bb:bb:bb"},
                {"source_type": "ble", "identifier": "cc:cc:cc:cc:cc:cc"},
            ]
        },
        headers=WRITE_HEADERS,
    )

    _login(client)

    stats = client.get("/stats", headers={"x-api-key": "admin-test-key"}).json()
    ui_stats = client.get("/ui/stats").json()

    assert ui_stats["total_devices"] == stats["total_devices"] == 3
    assert ui_stats["events_last_24h"] == stats["events_last_24h"] == 3
    assert ui_stats["unique_devices_last_24h"] == stats["unique_devices_last_24h"] == 3
    assert sorted(ui_stats["devices_by_type"], key=lambda d: d["source_type"]) == sorted(
        stats["devices_by_type"], key=lambda d: d["source_type"]
    )
    assert {d["source_type"]: d["device_count"] for d in ui_stats["devices_by_type"]} == {
        "wifi": 2,
        "ble": 1,
    }
