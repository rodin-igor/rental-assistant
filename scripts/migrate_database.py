"""Apply the rental schema using the database owner's DATABASE_URL."""

import os
from pathlib import Path
from typing import Any

import psycopg
from dotenv import load_dotenv

MIGRATIONS = Path(__file__).resolve().parents[1] / "db" / "migrations"


def apply_migrations(conn: psycopg.Connection[Any]) -> list[str]:
    applied = []
    with conn.transaction():
        conn.execute("SET LOCAL lock_timeout = '10s'")
        conn.execute("SET LOCAL search_path TO public, pg_catalog")
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended('rental_assistant.migrations', 0))")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS rental_schema_migrations (
                version text PRIMARY KEY,
                applied_at timestamptz NOT NULL DEFAULT now()
            )
            """)
        installed = {
            version for (version,) in conn.execute("SELECT version FROM rental_schema_migrations")
        }
        for migration in sorted(MIGRATIONS.glob("*.sql")):
            if migration.name in installed:
                continue
            conn.execute(migration.read_text(encoding="utf-8"))
            conn.execute(
                "INSERT INTO rental_schema_migrations (version) VALUES (%s)",
                (migration.name,),
            )
            applied.append(migration.name)
    return applied


def main() -> None:
    load_dotenv()
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise SystemExit("Set DATABASE_URL to the Neon database owner's connection string.")
    try:
        with psycopg.connect(database_url, connect_timeout=10) as conn:
            applied = apply_migrations(conn)
    except psycopg.Error as error:
        status = error.sqlstate or type(error).__name__
        raise SystemExit(f"Database migration failed ({status}).") from None
    print("Applied migrations: " + ", ".join(applied) if applied else "Schema is up to date.")


if __name__ == "__main__":
    main()
