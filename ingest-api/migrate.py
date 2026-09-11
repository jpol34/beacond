"""Apply pending schema migrations. Run before the app starts (Railway pre-deploy command)."""
import os
from pathlib import Path

from yoyo import get_backend, read_migrations

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


def _psycopg3_url(database_url: str) -> str:
    """yoyo defaults bare postgres[ql]:// URLs to its psycopg2 backend; force psycopg3."""
    for prefix in ("postgresql://", "postgres://"):
        if database_url.startswith(prefix):
            return "postgresql+psycopg://" + database_url[len(prefix):]
    return database_url


def main() -> None:
    backend = get_backend(_psycopg3_url(os.environ["DATABASE_URL"]))
    migrations = read_migrations(str(MIGRATIONS_DIR))
    to_apply = backend.to_apply(migrations)

    if not to_apply:
        print("No pending migrations.")
        return

    with backend.lock():
        backend.apply_migrations(to_apply)
    for migration in to_apply:
        print(f"Applied migration: {migration.id}")


if __name__ == "__main__":
    main()
