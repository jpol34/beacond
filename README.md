# beacond

Passive RF metadata collector, currently built around a single-site deployment.
Listens for WiFi and BLE advertisement/beacon frames and 315/433MHz TPMS
broadcasts from devices and vehicles that come within range, and logs metadata
only — identifiers, signal strength, and timing. No communications content is
captured or decoded.

Running more than one site today means running a separate instance of the
stack per site (own deployment, own Postgres, own API keys) — there's no
built-in multi-site data model yet (no `site_id` on events/sightings), so a
shared backend serving several physical locations isn't supported out of the
box.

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

The maintainer's own instance is deployed on Railway at `api.beacond.com`;
that domain and the `docs/PI_SETUP.md` walkthrough are written from that
deployment as a worked example — replace the domain, paths, and interface
names with your own when standing up a separate instance. The collector
script is tested end-to-end against a live API using replay fixtures, so you
can validate a deployment before hardware is attached.

## Privacy & legal

This project passively logs identifiers (WiFi/BLE MAC addresses, TPMS sensor
IDs), signal strength, and timing for any device or vehicle that comes within
range of the receiving hardware — including devices belonging to people who
have not consented to being logged. No communications content is captured,
but device/vehicle identifiers are still personal data in many jurisdictions.

Laws governing passive RF monitoring, MAC address collection, and wiretapping
vary significantly by country, state, and locality, and this project does not
constitute legal advice. If you deploy this, you are responsible for
understanding and complying with the laws that apply to your location and use
case, including any applicable data retention, notice, or consent
requirements.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for local setup, running tests/lint,
and how to submit changes. Found a security issue? See
[SECURITY.md](SECURITY.md) instead of opening a public issue.
