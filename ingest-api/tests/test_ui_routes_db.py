import os

import psycopg
from conftest import requires_db

WRITE_HEADERS = {"x-api-key": "collector-test-key"}


def _login(client):
    resp = client.post("/ui/login", json={"password": "ui-test-password"})
    assert resp.status_code == 200


def _post_event(client, *, ts, source_type, identifier, rssi=None):
    event = {"ts": ts, "source_type": source_type, "identifier": identifier, "rssi": rssi}
    resp = client.post("/events", json={"events": [event]}, headers=WRITE_HEADERS)
    assert resp.status_code == 200


def _set_vendor(identifier: str, vendor: str) -> None:
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE sightings SET vendor = %s WHERE identifier = %s", (vendor, identifier)
        )


# ---------------------------------------------------------------------------
# Auth gating
# ---------------------------------------------------------------------------


@requires_db
def test_ui_sightings_requires_session(client):
    resp = client.get("/ui/sightings")
    assert resp.status_code == 401


@requires_db
def test_ui_events_requires_session(client):
    resp = client.get("/ui/events")
    assert resp.status_code == 401


@requires_db
def test_ui_sightings_api_key_does_not_grant_access(client):
    resp = client.get("/ui/sightings", headers={"x-api-key": "admin-test-key"})
    assert resp.status_code == 401


# ---------------------------------------------------------------------------
# /ui/sightings filters
# ---------------------------------------------------------------------------


@requires_db
def test_ui_sightings_filters_by_identifier_substring(client):
    _login(client)
    _post_event(client, ts=1000, source_type="wifi", identifier="aa:bb:cc:dd:ee:01")
    _post_event(client, ts=1000, source_type="wifi", identifier="ff:ff:ff:ff:ff:02")

    resp = client.get("/ui/sightings", params={"identifier": "aa:bb:cc"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 1
    assert body["rows"][0]["identifier"] == "aa:bb:cc:dd:ee:01"

    resp_ci = client.get("/ui/sightings", params={"identifier": "AA:BB:CC"})
    assert resp_ci.json()["total"] == 1


@requires_db
def test_ui_sightings_filters_by_vendor_substring(client):
    _login(client)
    _post_event(client, ts=1000, source_type="wifi", identifier="aa:aa:aa:aa:aa:01")
    _post_event(client, ts=1000, source_type="wifi", identifier="bb:bb:bb:bb:bb:02")
    _set_vendor("aa:aa:aa:aa:aa:01", "Acme Radios Inc")
    _set_vendor("bb:bb:bb:bb:bb:02", "Other Corp")

    resp = client.get("/ui/sightings", params={"vendor": "acme"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 1
    assert body["rows"][0]["identifier"] == "aa:aa:aa:aa:aa:01"


@requires_db
def test_ui_sightings_filters_by_source_type(client):
    _login(client)
    _post_event(client, ts=1000, source_type="wifi", identifier="cc:cc:cc:cc:cc:01")
    _post_event(client, ts=1000, source_type="ble", identifier="cc:cc:cc:cc:cc:02")

    resp = client.get("/ui/sightings", params={"source_type": "ble"})
    body = resp.json()
    assert body["total"] == 1
    assert body["rows"][0]["source_type"] == "ble"


@requires_db
def test_ui_sightings_filters_by_first_and_last_seen_range(client):
    _login(client)
    _post_event(client, ts=1000, source_type="wifi", identifier="dd:dd:dd:dd:dd:01")
    _post_event(client, ts=5000, source_type="wifi", identifier="dd:dd:dd:dd:dd:02")

    resp = client.get(
        "/ui/sightings",
        params={"first_seen_from": 2000, "first_seen_to": 6000},
    )
    body = resp.json()
    assert body["total"] == 1
    assert body["rows"][0]["identifier"] == "dd:dd:dd:dd:dd:02"

    resp_last = client.get(
        "/ui/sightings",
        params={"last_seen_from": 0, "last_seen_to": 2000},
    )
    body_last = resp_last.json()
    assert body_last["total"] == 1
    assert body_last["rows"][0]["identifier"] == "dd:dd:dd:dd:dd:01"


@requires_db
def test_ui_sightings_sort_whitelist_rejects_invalid_field(client):
    _login(client)
    resp = client.get(
        "/ui/sightings", params={"sort": "identifier; DROP TABLE sightings;--"}
    )
    assert resp.status_code == 400


@requires_db
def test_ui_sightings_sort_accepts_whitelisted_field(client):
    _login(client)
    _post_event(client, ts=1000, source_type="wifi", identifier="ee:ee:ee:ee:ee:02")
    _post_event(client, ts=2000, source_type="wifi", identifier="ee:ee:ee:ee:ee:01")

    resp = client.get("/ui/sightings", params={"sort": "identifier", "dir": "asc"})
    body = resp.json()
    identifiers = [row["identifier"] for row in body["rows"]]
    assert identifiers == sorted(identifiers)


@requires_db
def test_ui_sightings_pagination_total_correct_across_pages(client):
    _login(client)
    for i in range(5):
        _post_event(client, ts=1000 + i, source_type="wifi", identifier=f"11:11:11:11:11:{i:02x}")

    page1 = client.get(
        "/ui/sightings", params={"sort": "identifier", "dir": "asc", "limit": 2, "offset": 0}
    ).json()
    page2 = client.get(
        "/ui/sightings", params={"sort": "identifier", "dir": "asc", "limit": 2, "offset": 2}
    ).json()
    page3 = client.get(
        "/ui/sightings", params={"sort": "identifier", "dir": "asc", "limit": 2, "offset": 4}
    ).json()

    assert page1["total"] == page2["total"] == page3["total"] == 5
    assert len(page1["rows"]) == 2
    assert len(page2["rows"]) == 2
    assert len(page3["rows"]) == 1
    all_identifiers = [r["identifier"] for r in page1["rows"] + page2["rows"] + page3["rows"]]
    assert len(set(all_identifiers)) == 5


@requires_db
def test_ui_sightings_empty_result_returns_empty_rows_and_zero_total(client):
    _login(client)
    resp = client.get("/ui/sightings", params={"identifier": "no-such-identifier"})
    assert resp.status_code == 200
    assert resp.json() == {"rows": [], "total": 0}


# ---------------------------------------------------------------------------
# /ui/events filters
# ---------------------------------------------------------------------------


@requires_db
def test_ui_events_filters_by_identifier_substring(client):
    _login(client)
    _post_event(client, ts=1000, source_type="wifi", identifier="aa:bb:cc:dd:ee:01")
    _post_event(client, ts=1000, source_type="wifi", identifier="ff:ff:ff:ff:ff:02")

    resp = client.get("/ui/events", params={"identifier": "aa:bb:cc"})
    body = resp.json()
    assert body["total"] == 1
    assert body["rows"][0]["identifier"] == "aa:bb:cc:dd:ee:01"


@requires_db
def test_ui_events_filters_by_source_type(client):
    _login(client)
    _post_event(client, ts=1000, source_type="wifi", identifier="cc:cc:cc:cc:cc:01")
    _post_event(client, ts=1000, source_type="tpms", identifier="sensor-1")

    resp = client.get("/ui/events", params={"source_type": "tpms"})
    body = resp.json()
    assert body["total"] == 1
    assert body["rows"][0]["identifier"] == "sensor-1"


@requires_db
def test_ui_events_filters_by_ts_range(client):
    _login(client)
    _post_event(client, ts=1000, source_type="wifi", identifier="dd:dd:dd:dd:dd:01")
    _post_event(client, ts=9000, source_type="wifi", identifier="dd:dd:dd:dd:dd:02")

    resp = client.get("/ui/events", params={"ts_from": 500, "ts_to": 2000})
    body = resp.json()
    assert body["total"] == 1
    assert body["rows"][0]["identifier"] == "dd:dd:dd:dd:dd:01"


@requires_db
def test_ui_events_sort_whitelist_rejects_invalid_field(client):
    _login(client)
    resp = client.get("/ui/events", params={"sort": "identifier); DROP TABLE raw_events;--"})
    assert resp.status_code == 400


@requires_db
def test_ui_events_pagination_total_correct_across_pages(client):
    _login(client)
    for i in range(5):
        _post_event(client, ts=1000 + i, source_type="wifi", identifier=f"22:22:22:22:22:{i:02x}")

    page1 = client.get(
        "/ui/events", params={"sort": "ts", "dir": "asc", "limit": 2, "offset": 0}
    ).json()
    page2 = client.get(
        "/ui/events", params={"sort": "ts", "dir": "asc", "limit": 2, "offset": 2}
    ).json()
    page3 = client.get(
        "/ui/events", params={"sort": "ts", "dir": "asc", "limit": 2, "offset": 4}
    ).json()

    assert page1["total"] == page2["total"] == page3["total"] == 5
    assert len(page1["rows"]) == 2
    assert len(page2["rows"]) == 2
    assert len(page3["rows"]) == 1


@requires_db
def test_ui_events_empty_result_returns_empty_rows_and_zero_total(client):
    _login(client)
    resp = client.get("/ui/events", params={"identifier": "no-such-identifier"})
    assert resp.status_code == 200
    assert resp.json() == {"rows": [], "total": 0}
