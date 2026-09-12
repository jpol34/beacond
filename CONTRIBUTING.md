# Contributing

Thanks for considering a contribution. This is a small hobbyist project, so
the process is lightweight, but a few things keep it maintainable.

## Getting set up

You don't need the RF hardware (Pi, Kismet, rtl_433) to work on `ingest-api/`
or to run the collector's unit tests — see the root `docker-compose.yml` for
running the API + Postgres locally, and `collector/`'s `--replay-*` mode for
exercising the collector without hardware attached. Only `docs/PI_SETUP.md`
requires real hardware.

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements-dev.txt -r ingest-api/requirements.txt -r collector/requirements.txt
```

## Running lint

```bash
ruff check .
sqlfluff lint ingest-api/migrations/
```

## Running tests

```bash
pytest ingest-api/tests/
pytest collector/tests/
```

`ingest-api`'s tests need `DATABASE_URL`, `INGEST_API_KEY`, and
`INGEST_COLLECTOR_KEY` set in the environment; see `ingest-api/.env.example`.
The DB-backed tests (`test_events_db.py`) apply migrations to whatever
`DATABASE_URL` points at and skip themselves automatically if no Postgres is
reachable there -- run `docker compose up -d postgres` first to exercise
them locally. The rest of the suite (auth, validation, `vendor.py`) doesn't
need a database at all.

## Database migrations

Migrations live in `ingest-api/migrations/` and are applied with
`ingest-api/migrate.py` (built on [yoyo-migrations](https://ollycope.com/software/yoyo/latest/)).
Every migration must be reversible — pair each `NNNN.description.sql` file
with an `NNNN.description.rollback.sql` file undoing it (yoyo's convention for
plain-SQL migrations), and confirm both directions apply cleanly before
opening a PR that adds one. CI applies the full migration chain and then
rolls it back to verify this. New SQL migrations are linted with `sqlfluff`
per the command above.

## Submitting changes

1. Open an issue first for anything beyond a small fix, so we can agree on
   the approach.
2. Keep PRs focused — one logical change per PR.
3. Make sure `ruff check .`, `sqlfluff lint ingest-api/migrations/`, and both
   test suites pass locally before opening a PR; CI runs the same checks.
4. Describe what changed and why in the PR description.

## Reporting security issues

Please don't open a public issue for security vulnerabilities — see
[SECURITY.md](SECURITY.md).
