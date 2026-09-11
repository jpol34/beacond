# beacond

Passive RF metadata collector for a single property. Listens for WiFi and BLE
advertisement/beacon frames and 315/433MHz TPMS broadcasts from devices and
vehicles that come within range, and logs metadata only — identifiers, signal
strength, and timing. No communications content is captured or decoded.

## Components

- `ingest-api/` — FastAPI + Postgres ingest service (deployed on Railway).
  Receives batched events over `POST /events` and exposes `GET /sightings`
  and `GET /events` for querying collected data.

## Hardware

- Raspberry Pi 5, PoE-powered, outdoor-mounted
- Alfa AWUS036ACH USB adapter (monitor mode) + Kismet — WiFi/BLE capture
- RTL-SDR Blog V3 dongle + rtl_433 — TPMS capture

## Status

Cloud ingest API is live. Pi setup and the collector script (Kismet/rtl_433
output → ingest API) are in progress.
