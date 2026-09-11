# beacond

Passive RF metadata collector for a single property. Listens for WiFi and BLE
advertisement/beacon frames and 315/433MHz TPMS broadcasts from devices and
vehicles that come within range, and logs metadata only — identifiers, signal
strength, and timing. No communications content is captured or decoded.

## Components

- `ingest-api/` — FastAPI + Postgres ingest service (deployed on Railway at
  `https://api.beacond.com`). Receives batched events over `POST /events` and
  exposes `GET /sightings` and `GET /events` for querying collected data.
- `collector/` — normalizes Kismet (WiFi/BLE) and rtl_433 (TPMS) output into
  the ingest API's event schema and uploads it. Supports a `--replay-*` mode
  for testing without hardware attached.
- `docs/PI_SETUP.md` — Raspberry Pi provisioning steps (OS, Kismet, rtl_433,
  the collector's systemd service).

## Hardware

- Raspberry Pi 5, PoE-powered, outdoor-mounted
- Alfa AWUS036ACH USB adapter (monitor mode) + Kismet — WiFi/BLE capture
- RTL-SDR Blog V3 dongle + rtl_433 — TPMS capture

## Status

Cloud ingest API is live at `api.beacond.com`. The collector script is built
and tested end-to-end against the live API using replay fixtures. Pi hardware
is on order; see `docs/PI_SETUP.md` to provision it on arrival.
