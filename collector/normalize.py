"""Turn raw Kismet device records and rtl_433 JSON lines into ingest API events.

Kismet field names below match the REST API's `/devices/views/all/devices.json`
shape as of Kismet 2023-era releases. Verify against a live instance once the
Pi is set up -- Kismet's field set has shifted across versions before.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

# rtl_433 runs with every built-in decoder enabled (no -R protocol filter),
# so a noisy or marginal TPMS capture can occasionally satisfy more than one
# manufacturer-specific decoder's checksum at once, producing a spurious
# reading with an implausible value alongside the real one. These bounds are
# deliberately generous -- wide enough to admit real values (including a
# genuine flat-tire warning near 0 kPa, or a heavy truck tire up to ~900 kPa)
# while rejecting the physically-impossible ones a decode collision produces.
PRESSURE_KPA_RANGE = (0, 1000)
TEMPERATURE_C_RANGE = (-40, 125)


def _get(d: dict, *keys: str, default=None):
    for k in keys:
        if k in d:
            return d[k]
    return default


def normalize_kismet_device(device: dict) -> dict | None:
    mac = _get(device, "kismet.device.base.macaddr")
    if not mac:
        logger.warning(
            "Dropping Kismet device with no kismet.device.base.macaddr field "
            "-- Kismet's field set may have drifted from what normalize.py expects: %r",
            device,
        )
        return None

    phy = _get(device, "kismet.device.base.phyname", default="")
    source_type = "ble" if "Bluetooth" in phy else "wifi"

    signal = _get(device, "kismet.device.base.signal", default={}) or {}
    rssi = _get(signal, "kismet.common.signal.last_signal")

    last_time = _get(device, "kismet.device.base.last_time")

    extra = {
        "name": _get(device, "kismet.device.base.name"),
        "manuf": _get(device, "kismet.device.base.manuf"),
        "type": _get(device, "kismet.device.base.type"),
        "channel": _get(device, "kismet.device.base.channel"),
        "first_time": _get(device, "kismet.device.base.first_time"),
    }
    extra = {k: v for k, v in extra.items() if v not in (None, "")}

    return {
        "ts": int(last_time) if last_time else None,
        "source_type": source_type,
        "identifier": mac,
        "rssi": int(rssi) if rssi is not None else None,
        "extra": extra,
    }


def normalize_rtl433_reading(reading: dict) -> dict | None:
    sensor_id = _get(reading, "id")
    if sensor_id is None:
        logger.warning("Dropping rtl_433 reading with no 'id' field: %r", reading)
        return None

    rssi = _get(reading, "rssi")

    pressure_kPa = _get(reading, "pressure_kPa")
    if pressure_kPa is not None and not (
        PRESSURE_KPA_RANGE[0] <= pressure_kPa <= PRESSURE_KPA_RANGE[1]
    ):
        logger.warning(
            "Dropping TPMS reading for id=%s with implausible pressure_kPa=%s "
            "(likely a decode collision from an unfiltered rtl_433 protocol match): %r",
            sensor_id,
            pressure_kPa,
            reading,
        )
        return None

    temperature_C = _get(reading, "temperature_C")
    if temperature_C is not None and not (
        TEMPERATURE_C_RANGE[0] <= temperature_C <= TEMPERATURE_C_RANGE[1]
    ):
        logger.warning(
            "Dropping TPMS reading for id=%s with implausible temperature_C=%s "
            "(likely a decode collision from an unfiltered rtl_433 protocol match): %r",
            sensor_id,
            temperature_C,
            reading,
        )
        return None

    rtl433_type = _get(reading, "type")
    source_type = rtl433_type.lower() if rtl433_type else "rf"

    # Store the full raw reading in `extra`, minus fields already sent as
    # top-level columns (`id` -> `identifier`, `rssi`), so protocol-specific
    # fields (humidity, wind_speed, mic, time, etc.) aren't silently dropped
    # for decoders this collector doesn't specifically know about.
    extra = {k: v for k, v in reading.items() if k not in ("id", "rssi")}

    return {
        "ts": None,
        "source_type": source_type,
        "identifier": str(sensor_id),
        "rssi": int(rssi) if rssi is not None else None,
        "extra": extra,
    }
