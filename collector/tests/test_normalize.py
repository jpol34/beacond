import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from normalize import normalize_kismet_device, normalize_rtl433_reading

FIXTURES = os.path.join(os.path.dirname(__file__), "..", "fixtures")


def test_normalize_wifi_device():
    with open(os.path.join(FIXTURES, "kismet_sample.json")) as f:
        devices = json.load(f)

    event = normalize_kismet_device(devices[0])
    assert event["source_type"] == "wifi"
    assert event["identifier"] == "AA:BB:CC:11:22:33"
    assert event["rssi"] == -58
    assert event["extra"]["manuf"] == "Apple, Inc."


def test_normalize_ble_device():
    with open(os.path.join(FIXTURES, "kismet_sample.json")) as f:
        devices = json.load(f)

    event = normalize_kismet_device(devices[1])
    assert event["source_type"] == "ble"
    assert event["identifier"] == "11:22:33:AA:BB:CC"
    assert "name" not in event["extra"]  # blank fields are dropped


def test_normalize_kismet_device_missing_mac_is_skipped():
    assert normalize_kismet_device({}) is None


def test_normalize_tpms_reading():
    with open(os.path.join(FIXTURES, "rtl433_sample.jsonl")) as f:
        reading = json.loads(f.readline())

    event = normalize_rtl433_reading(reading)
    assert event["source_type"] == "tpms"
    assert event["identifier"] == "3893394341"
    assert event["rssi"] == -12
    assert event["extra"]["pressure_kPa"] == 230.0
    # extra now holds the full raw reading (minus id/rssi, which are sent as
    # top-level fields), not a hand-picked subset.
    assert event["extra"] == {
        "time": "2026-09-11 07:00:00",
        "model": "Toyota",
        "type": "TPMS",
        "pressure_kPa": 230.0,
        "temperature_C": 25.0,
        "battery_ok": 1,
        "mic": "CRC",
    }
    assert "id" not in event["extra"]
    assert "rssi" not in event["extra"]


def test_normalize_rtl433_reading_with_type_maps_to_lowercased_source_type():
    reading = {"id": "abc123", "model": "Toyota", "type": "TPMS", "pressure_kPa": 200.0}
    event = normalize_rtl433_reading(reading)
    assert event["source_type"] == "tpms"


def test_normalize_rtl433_reading_without_type_falls_back_to_rf():
    reading = {
        "id": "weather1",
        "model": "Acurite-Tower",
        "temperature_C": 22.0,
        "humidity": 45,
        "time": "2026-09-15 08:00:00",
    }
    event = normalize_rtl433_reading(reading)
    assert event["source_type"] == "rf"
    assert event["extra"] == {
        "model": "Acurite-Tower",
        "temperature_C": 22.0,
        "humidity": 45,
        "time": "2026-09-15 08:00:00",
    }
    assert "id" not in event["extra"]


def test_normalize_rtl433_reading_missing_id_is_skipped():
    assert normalize_rtl433_reading({"model": "Toyota"}) is None


def test_normalize_rtl433_reading_rejects_implausible_pressure():
    # A real decode collision observed in production: an unrelated protocol
    # match reporting ~202 psi, far beyond any real tire.
    reading = {"id": "8c7e7040", "model": "Truck", "pressure_kPa": 1395.0, "temperature_C": 34.0}
    assert normalize_rtl433_reading(reading) is None


def test_normalize_rtl433_reading_rejects_implausible_temperature():
    reading = {"id": "abc123", "model": "Toyota", "temperature_C": 999.0}
    assert normalize_rtl433_reading(reading) is None


def test_normalize_rtl433_reading_accepts_near_zero_pressure():
    # A genuine flat-tire/slow-leak warning can legitimately read near 0 kPa
    # -- must not be treated as implausible.
    reading = {"id": "abc123", "model": "Toyota", "pressure_kPa": 0.0}
    event = normalize_rtl433_reading(reading)
    assert event is not None
    assert event["extra"]["pressure_kPa"] == 0.0


def test_normalize_rtl433_reading_accepts_missing_pressure_and_temperature():
    reading = {"id": "abc123", "model": "Toyota", "battery_ok": 1}
    event = normalize_rtl433_reading(reading)
    assert event is not None
    assert "pressure_kPa" not in event["extra"]
