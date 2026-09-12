# Post-soak migrations — do not move into `../migrations/` yet

These two migrations (`0009`, `0010`) are the "contract" half of the
multi-site expand-contract migration. `migrate.py` only reads
`ingest-api/migrations/`, so it never applies these automatically —
that's deliberate, not an oversight.

**Do not `git mv` these into `../migrations/` until:**

1. Migrations `0004`-`0008` and the site-scoping app code have been
   deployed and running in production for a while.
2. There's no old app-code revision left anywhere still issuing
   `ON CONFLICT (identifier)` / `ON CONFLICT (idempotency_key)` against
   this database (that single-column arbiter goes away once `0009` lands).

Once both hold: `git mv` these four files into `../migrations/`, run
`migrate.py` as usual, and update `manage_keys.py`'s `_guard_second_site`
comment/CONTRIBUTING.md to note the operational hold has been lifted.

CI (`post-soak-migrations` job in `.github/workflows/lint.yml`) applies and
round-trips these against a fresh, throwaway database on every push, so
they're kept known-good without ever being live-applied by a real deploy.
