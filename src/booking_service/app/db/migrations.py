from pathlib import Path

import psycopg


def run_migrations(dsn: str, migrations_dir: Path) -> None:
    migration_files = sorted(migrations_dir.glob("*.sql"))

    with psycopg.connect(dsn) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                name TEXT PRIMARY KEY,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
            """
        )
        applied = {
            row[0]
            for row in connection.execute("SELECT name FROM schema_migrations").fetchall()
        }

        for migration_file in migration_files:
            if migration_file.name in applied:
                continue

            with connection.transaction():
                connection.execute(migration_file.read_text(encoding="utf-8"))
                connection.execute(
                    "INSERT INTO schema_migrations (name) VALUES (%s)",
                    (migration_file.name,),
                )
