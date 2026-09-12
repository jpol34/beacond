"""Manage sites and API keys. Run manually against DATABASE_URL (Railway shell, or locally)."""
import argparse
import os
import secrets
import sys
import time

import psycopg
from api_key_hash import hash_key

KEY_PREFIX_LEN = 8
KEY_SECRET_BYTES = 32


def _connect() -> psycopg.Connection:
    # Plain psycopg.connect, unlike migrate.py's yoyo backend -- yoyo needs
    # the postgresql+psycopg:// scheme to pick its psycopg3 backend, but
    # that scheme isn't a valid libpq conninfo string for psycopg itself.
    return psycopg.connect(os.environ["DATABASE_URL"])


def _site_id_for_slug(cur, slug: str) -> int:
    cur.execute("SELECT id FROM sites WHERE slug = %s", (slug,))
    row = cur.fetchone()
    if row is None:
        raise SystemExit(f"no such site: {slug!r} (see `site list`)")
    return row[0]


def _guard_second_site(cur) -> None:
    """Block creating a 2nd+ site before migration 0009 has promoted the
    composite (site_id, identifier) / (site_id, idempotency_key) indexes to
    primary keys -- while the old single-column primary keys are still live,
    a second site could collide with the first on a shared identifier or
    idempotency key. Checked by constraint *composition*
    (`pg_get_constraintdef`), never by name: migration 0009 renames the
    composite unique index to `sightings_pkey`/`idempotency_keys_pkey` when
    it promotes it, so a name-based check would be permanently wrong once
    that migration lands. This is a CLI-only speed bump, not a security
    boundary.
    """
    cur.execute("SELECT COUNT(*) FROM sites")
    if cur.fetchone()[0] < 1:
        return
    # Both promotions must be in place -- 0009 alters sightings and
    # idempotency_keys in separate ALTER TABLE statements, so a check
    # against only one of them could pass while the other is still on its
    # single-column primary key (e.g. if someone applied the migration's
    # SQL by hand and was interrupted between the two).
    for table, constraint in (
        ("sightings", "sightings_pkey"),
        ("idempotency_keys", "idempotency_keys_pkey"),
    ):
        cur.execute(
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname = %s",
            (constraint,),
        )
        row = cur.fetchone()
        definition = row[0] if row else ""
        if "site_id" not in definition:
            raise SystemExit(
                f"Refusing to create a second site: migration 0009 (promoting "
                f"the composite primary keys) has not fully landed yet -- "
                f"{table}'s primary key is still single-column. Creating a "
                f"second site now risks identifier/idempotency-key collisions "
                f"across sites once real traffic arrives. Apply migration 0009 "
                f"in full, then retry."
            )


def cmd_site_create(args: argparse.Namespace) -> None:
    with _connect() as conn, conn.cursor() as cur:
        _guard_second_site(cur)
        cur.execute(
            "INSERT INTO sites (slug, display_name, created_at) "
            "VALUES (%s, %s, %s) RETURNING id",
            (args.slug, args.display_name or args.slug, int(time.time())),
        )
        site_id = cur.fetchone()[0]
    print(f"created site {args.slug!r} (id={site_id})")


def cmd_site_list(_args: argparse.Namespace) -> None:
    with _connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT id, slug, display_name, created_at FROM sites ORDER BY id")
        rows = cur.fetchall()
    for site_id, slug, display_name, created_at in rows:
        print(f"{site_id}\t{slug}\t{display_name}\t{created_at}")


def _create_key(cur, *, site_id: int | None, can_read: bool, can_write: bool, label: str) -> str:
    prefix = secrets.token_urlsafe(6)[:KEY_PREFIX_LEN]
    secret = secrets.token_urlsafe(KEY_SECRET_BYTES)
    full_key = f"bcn_{prefix}_{secret}"
    cur.execute(
        "INSERT INTO api_keys "
        "(site_id, key_hash, key_prefix, key_label, can_read, can_write, created_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (site_id, hash_key(full_key), prefix, label, can_read, can_write, int(time.time())),
    )
    return full_key


def cmd_key_create(args: argparse.Namespace) -> None:
    if bool(args.site) == bool(args.all_sites):
        raise SystemExit("pass exactly one of --site <slug> or --all-sites")

    can_write = not args.read
    if args.all_sites and can_write:
        raise SystemExit("--all-sites keys are always read-only; pass --read explicitly")

    with _connect() as conn, conn.cursor() as cur:
        site_id = None if args.all_sites else _site_id_for_slug(cur, args.site)
        full_key = _create_key(
            cur,
            site_id=site_id,
            can_read=True,
            can_write=can_write,
            label=args.label,
        )
    scope = "all-sites (read-only)" if args.all_sites else f"site={args.site}"
    print(f"created key ({scope}, label={args.label!r}). Store it now:")
    print(full_key)


def cmd_key_list(_args: argparse.Namespace) -> None:
    query = (
        "SELECT k.id, k.key_prefix, k.key_label, s.slug, k.can_read, k.can_write, "
        "k.revoked_at, k.last_used_at "
        "FROM api_keys k LEFT JOIN sites s ON s.id = k.site_id "
        "ORDER BY k.id"
    )
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(query)
        rows = cur.fetchall()
    for key_id, prefix, label, slug, can_read, can_write, revoked_at, last_used_at in rows:
        site = slug or "ALL"
        status = "revoked" if revoked_at else "active"
        print(
            f"{key_id}\t{prefix}\t{label}\tsite={site}\tread={can_read}\t"
            f"write={can_write}\t{status}\tlast_used={last_used_at}"
        )


def cmd_key_revoke(args: argparse.Namespace) -> None:
    with _connect() as conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE api_keys SET revoked_at = %s "
            "WHERE key_prefix = %s AND revoked_at IS NULL RETURNING id",
            (int(time.time()), args.prefix),
        )
        row = cur.fetchone()
    if row is None:
        raise SystemExit(f"no active key with prefix {args.prefix!r}")
    print(f"revoked key id={row[0]}")


def cmd_key_import_env(args: argparse.Namespace) -> None:
    admin_key = os.environ.get("INGEST_API_KEY")
    collector_key = os.environ.get("INGEST_COLLECTOR_KEY")
    if not admin_key and not collector_key:
        raise SystemExit("neither INGEST_API_KEY nor INGEST_COLLECTOR_KEY is set")

    with _connect() as conn, conn.cursor() as cur:
        site_id = _site_id_for_slug(cur, args.site)

        for env_value, label, can_read, can_write in (
            (admin_key, "legacy-admin", True, True),
            (collector_key, "legacy-collector", False, True),
        ):
            if not env_value:
                continue
            key_hash = hash_key(env_value)
            cur.execute("SELECT id FROM api_keys WHERE key_hash = %s", (key_hash,))
            if cur.fetchone():
                print(f"{label}: already imported, skipping")
                continue
            # Auth resolution (main.py) looks a presented key up by
            # key_hash directly, not by prefix -- so this synthetic prefix
            # is only ever used for display/`key revoke`, never for lookup,
            # which is why it's fine that it's not derived from the legacy
            # secret itself.
            prefix = f"legacy-{label}"[:KEY_PREFIX_LEN] + secrets.token_hex(4)
            cur.execute(
                "INSERT INTO api_keys "
                "(site_id, key_hash, key_prefix, key_label, can_read, can_write, created_at) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (site_id, key_hash, prefix, label, can_read, can_write, int(time.time())),
            )
            print(f"{label}: imported as site={args.site}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    site = sub.add_parser("site", help="manage sites")
    site_sub = site.add_subparsers(dest="site_command", required=True)
    p = site_sub.add_parser("create")
    p.add_argument("slug")
    p.add_argument("--display-name")
    p.set_defaults(func=cmd_site_create)
    p = site_sub.add_parser("list")
    p.set_defaults(func=cmd_site_list)

    key = sub.add_parser("key", help="manage API keys")
    key_sub = key.add_subparsers(dest="key_command", required=True)
    p = key_sub.add_parser("create")
    p.add_argument("--site", help="slug of the site this key is scoped to")
    p.add_argument("--all-sites", action="store_true", help="key can read across all sites")
    p.add_argument("--read", action="store_true", help="read-only (default is read+write)")
    p.add_argument("--label", required=True)
    p.set_defaults(func=cmd_key_create)
    p = key_sub.add_parser("list")
    p.set_defaults(func=cmd_key_list)
    p = key_sub.add_parser("revoke")
    p.add_argument("prefix")
    p.set_defaults(func=cmd_key_revoke)
    p = key_sub.add_parser("import-env")
    p.add_argument("--site", required=True)
    p.set_defaults(func=cmd_key_import_env)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    sys.exit(main())
