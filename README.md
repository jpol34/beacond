# beacond

Passive RF metadata collector. It listens for WiFi and BLE advertisement/beacon
frames and 315/433MHz TPMS broadcasts from devices and vehicles that come
within range, and logs metadata only: identifiers, signal strength, and
timing. No communications content is captured or decoded.

## Components

- `ingest-api/` - FastAPI and Postgres ingest service, deployed on Railway at
  `https://api.beacond.com`. Receives batched events over `POST /events` and
  exposes `GET /sightings`, `GET /events`, and `GET /stats` for querying
  collected data. Looks up the vendor for WiFi/BLE MAC addresses offline
  (Wireshark's OUI database) and flags randomized/private addresses rather
  than misattributing them to a vendor.
- `collector/` - Normalizes Kismet (WiFi/BLE) and rtl_433 (TPMS) output into
  the ingest API's event schema and uploads it. Supports a `--replay-*` mode
  for testing without hardware attached.
- `docs/PI_SETUP.md` - Raspberry Pi provisioning steps: OS, Kismet, rtl_433,
  and the collector's systemd service.

## Multi-site support

A single `ingest-api` deployment can serve multiple physical sites, each with
isolated data and API keys. Sites and keys are managed with
`ingest-api/manage_keys.py`:

```bash
# Create a site and issue it a read/write key.
python manage_keys.py site create warehouse-2 --display-name "Warehouse 2"
python manage_keys.py key create --site warehouse-2 --label "warehouse-2-collector"

# A site-scoped key only ever sees that site's data. A read-only key
# spanning every site (for a shared dashboard) is opt-in:
python manage_keys.py key create --all-sites --read --label "dashboard"
```

Single-site deployments are unaffected by this. The legacy `INGEST_API_KEY`
and `INGEST_COLLECTOR_KEY` env vars still work and import as site-scoped keys
on a `default` site (see `ingest-api/.env.example`). A site-scoped key keeps
the existing response shape from `GET /sightings`, `GET /events`, and
`GET /stats`, with one addition: every row now includes a `site` field.

Don't create a second site until migration `0009` has been applied on your
deployment. See `ingest-api/migrations-post-soak/README.md` and the migration
notes in `CONTRIBUTING.md` for why.

## Hardware

- Raspberry Pi 5, PoE-powered, outdoor-mounted
- Alfa AWUS036ACH USB adapter in monitor mode, captured by Kismet, for WiFi
- Pi's onboard Bluetooth radio, also captured by Kismet, for BLE
- RTL-SDR Blog V3 dongle with rtl_433 for TPMS

## Status

The maintainer's own instance runs on Railway at `api.beacond.com`. That
domain and the `docs/PI_SETUP.md` walkthrough describe that deployment;
substitute your own domain, paths, and interface names for a separate
instance. The collector is tested end to end against a live API using replay
fixtures, so a deployment can be validated before any hardware is attached.
The Kismet field names `collector/normalize.py` expects were written from
Kismet's documented schema and have not been verified against a live
instance; `docs/PI_SETUP.md` covers checking and adjusting them once Kismet
is running.

## Privacy and legal

This project passively logs identifiers (WiFi/BLE MAC addresses, TPMS sensor
IDs), signal strength, and timing for any device or vehicle that comes within
range of the receiving hardware, including devices belonging to people who
have not consented to being logged. No communications content is captured,
but device and vehicle identifiers are personal data in many jurisdictions.

Laws governing passive RF monitoring, MAC address collection, and wiretapping
vary by country, state, and locality. This project does not constitute legal
advice. If you deploy it, you are responsible for understanding and complying
with the laws that apply to your location and use case, including any
applicable data retention, notice, or consent requirements.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for local setup, running tests and
lint, and how to submit changes. To report a security issue, see
[SECURITY.md](SECURITY.md) instead of opening a public issue.
