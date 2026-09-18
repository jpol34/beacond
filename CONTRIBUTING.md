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
sqlfluff lint ingest-api/migrations/ ingest-api/migrations-post-soak/
```

## Running tests

```bash
pytest ingest-api/tests/
pytest collector/tests/
```

`ingest-api`'s tests need `DATABASE_URL`, `INGEST_API_KEY`, and
`INGEST_COLLECTOR_KEY` set in the environment; see `ingest-api/.env.example`.
The DB-backed tests (`test_events_db.py`, `test_auth_db.py`,
`test_multisite_db.py`) apply migrations to whatever `DATABASE_URL` points
at -- including the post-soak migrations in `migrations-post-soak/`, since
the suite exercises the full feature's end state -- and skip themselves
automatically if no Postgres is reachable there. Run
`docker compose up -d postgres` first to exercise them locally. The rest of
the suite (validation, `vendor.py`) doesn't need a database at all.

## Database migrations

Migrations live in `ingest-api/migrations/` and are applied with
`ingest-api/migrate.py` (built on [yoyo-migrations](https://ollycope.com/software/yoyo/latest/)).
Every migration must be reversible — pair each `NNNN.description.sql` file
with an `NNNN.description.rollback.sql` file undoing it (yoyo's convention for
plain-SQL migrations), and confirm both directions apply cleanly before
opening a PR that adds one. CI applies the full migration chain and then
rolls it back to verify this. New SQL migrations are linted with `sqlfluff`
per the command above.

A few gotchas hit while building the multi-site migrations (0004-0010),
worth knowing before writing a new one:

- **sqlfluff's line limit for SQL is 80 characters**, not the 100 `ruff`
  uses for Python (`.sqlfluff` has no `max_line_length` override, so it
  defaults to 80). Its `RF04` rule also rejects column names that collide
  with SQL keywords (`name`, `prefix`, `label` all fail lint) — prefer a
  qualified name (`display_name`, `key_prefix`, `key_label`).
- **`sqlfluff fix --force` will auto-fix most indentation/keyword-newline
  violations** (`LT02`, `LT14`) — run it before hand-fixing formatting.
- **A breaking primary-key change should use expand-contract, not an
  atomic swap.** Postgres's `ON CONFLICT (col_a, col_b)` infers its arbiter
  from *any* unique index matching those columns, not necessarily the
  primary key. That means you can (1) additively create the new composite
  unique index in one migration, (2) ship app code targeting it with *no*
  migration and *no* write-error window, then (3) promote it to the
  primary key later with `ALTER TABLE ... ADD CONSTRAINT ... PRIMARY KEY
  USING INDEX <name>` (catalog-only, no table rewrite) once old code is
  gone. Scheduling the PK swap before the app-code deploy causes an outage.
- **`PRIMARY KEY USING INDEX` renames the index to the constraint's name.**
  A migration or application code that refers to the index by its original
  name will break the moment that migration lands — check constraint
  *composition* (e.g. via `pg_get_constraintdef(oid)`), never by name, if
  the check needs to survive across that migration. And the promoting
  migration's rollback must recreate the original index under its original
  name *before* restoring the old constraint, or the next migration's
  rollback (which expects that index to exist) will fail.
- **Prefer `pg_get_constraintdef(oid)`** for any migration or CLI code that
  needs to introspect a constraint's shape, over hand-rolled joins across
  `pg_constraint`/`pg_attribute`/`unnest(conkey)`. A missed join condition
  in the latter fails silently with a wrong answer, not an error.
- **A nullable boolean in a `CHECK` constraint evaluates to `NULL`, which
  Postgres treats as passing.** Any column a `CHECK` constraint depends on
  must be `NOT NULL`, or the check can be silently bypassed.
- **Adding a column with a non-null `DEFAULT` doesn't rewrite or lock the
  table** (Postgres 11+). The safe sequence for a new required column is:
  add it nullable with a default, backfill (a no-op if the default already
  covers every row), add `CHECK (col IS NOT NULL) NOT VALID`, `VALIDATE
  CONSTRAINT` (scans without blocking writes), then `SET NOT NULL` (cheap
  since Postgres 12 given a validated matching `CHECK`), then drop the now
  redundant `CHECK`.

## Frontend development

`ingest-api/frontend/` is a Vite + React + TypeScript project, built into
`frontend/dist` and served by `ingest-api` itself (same origin, no separate
service or CORS setup). For iterative frontend work, run Vite's dev server
against the dockerized backend instead of rebuilding the Docker image on
every change:

```bash
docker compose up -d postgres ingest-api  # backend on :8000
cd ingest-api/frontend
npm install
npm run dev                               # frontend on :5173, API calls proxied to :8000
```

The proxy is configured in `vite.config.ts`'s `server.proxy`. Run
`npx tsc --noEmit` and `npm run build` before opening a PR that touches the
frontend; CI runs the same checks.

## Deploying `ingest-api`

`ingest-api/Dockerfile` starts uvicorn on `${PORT:-8000}`. Railway injects
its own `PORT` value at deploy time and routes and health-checks against
that value, not against 8000 -- if the container listens on a different
port than Railway assigned, requests get `502 Application failed to
respond` even though the container's own logs show a clean startup. Don't
hardcode a port number in the start command; always read it from `PORT`
with a fallback for local `docker compose` use, where `PORT` isn't set.

`ingest-api`'s non-database secrets (`INGEST_API_KEY`, `INGEST_COLLECTOR_KEY`,
`UI_PASSWORD`, `UI_SESSION_SECRET`) are kept in Strongbox and pushed to
Railway's environment with `deploy/railway/push-secrets.ps1`, run manually
from a machine with the Strongbox module and an authenticated Railway CLI.
`DATABASE_URL` comes from Railway's own Postgres plugin and isn't part of
this script.

## Submitting changes

1. Open an issue first for anything beyond a small fix, so we can agree on
   the approach.
2. Keep PRs focused — one logical change per PR.
3. Make sure `ruff check .`, `sqlfluff lint ingest-api/migrations/
   ingest-api/migrations-post-soak/`, and both test suites pass locally
   before opening a PR; CI runs the same checks.
4. Describe what changed and why in the PR description.

## Reporting security issues

Please don't open a public issue for security vulnerabilities — see
[SECURITY.md](SECURITY.md).
