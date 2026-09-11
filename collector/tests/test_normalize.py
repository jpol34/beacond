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
    assert "content" not in event["extra"]


def test_normalize_rtl433_reading_missing_id_is_skipped():
    assert normalize_rtl433_reading({"model": "Toyota"}) is None
