# beacond

Passive RF metadata collector. Listens for WiFi and BLE advertisement/beacon
frames and 315/433MHz TPMS broadcasts from devices and vehicles that come
within range, and logs metadata only — identifiers, signal strength, and
timing. No communications content is captured or decoded.

## Multi-site support

A single `ingest-api` deployment can serve multiple physical sites, each with
its own isolated data and API keys. See `ingest-api/manage_keys.py`:

```bash
# One-time: create a site and issue it a read+write key.
python manage_keys.py site create warehouse-2 --display-name "Warehouse 2"
python manage_keys.py key create --site warehouse-2 --label "warehouse-2-collector"

# A key scoped to one site only ever sees that site's data. A read-only
# key spanning every site (for a dashboard) is opt-in:
python manage_keys.py key create --all-sites --read --label "dashboard"
```

Existing single-site deployments are largely unaffected: the legacy
`INGEST_API_KEY`/`INGEST_COLLECTOR_KEY` env vars keep working (imported as
site-scoped keys on a `default` site — see `ingest-api/.env.example`), and a
site-scoped key keeps every field of today's response shape. Rows from
`GET /sightings`/`GET /events` and `GET /stats` do gain one new `site` field
each — a strict schema check on the client side would need to allow for it.
Don't create a second site until migration `0009` has landed on your
deployment — see the migration gotchas in `CONTRIBUTING.md` for why.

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
