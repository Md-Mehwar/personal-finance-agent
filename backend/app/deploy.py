"""Render Free startup. Validate configuration and finish migrations before accepting traffic."""

import os
import sys

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url

from app.core.config import get_settings


def migrate_and_check():
    settings = get_settings()
    if not settings.production or settings.serverless:
        raise RuntimeError("Use a direct production connection for migrations.")
    if "-pooler." in (make_url(settings.database_url).host or ""):
        raise RuntimeError("Use the direct Neon connection for startup migrations.")
    config = Config("alembic.ini")
    command.upgrade(config, "head")

    from app.core.database import Base, engine

    with engine.connect() as connection:
        schema = inspect(connection)
        if not set(Base.metadata.tables).issubset(schema.get_table_names()):
            raise RuntimeError("Missing application tables.")
        for name, table in Base.metadata.tables.items():
            keys = {tuple(key["constrained_columns"]) for key in schema.get_foreign_keys(name)}
            if any(tuple(key.column_keys) not in keys for key in table.foreign_key_constraints):
                raise RuntimeError("Missing ownership constraints.")
            indexes = {index["name"] for index in schema.get_indexes(name)}
            if any(index.name not in indexes for index in table.indexes):
                raise RuntimeError("Missing application indexes.")
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        print(f"Database ready at revision {revision}.", flush=True)
    engine.dispose()


def main():
    if not os.environ.get("BACKEND_URL"):
        os.environ["BACKEND_URL"] = os.environ.get("RENDER_EXTERNAL_URL", "")
    try:
        settings = get_settings()
        port = int(os.environ["PORT"])
        if not 1 <= port <= 65535:
            raise ValueError("Invalid port")
        migrate_and_check()
    except Exception:
        # Database exceptions and configuration errors may contain credentials.
        raise SystemExit("Startup failed. Check production settings, Neon TLS, permissions and migrations.") from None
    os.execv(sys.executable, [
        sys.executable, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0",
        "--port", str(port), "--workers", "1", "--no-proxy-headers", "--no-access-log",
        "--limit-concurrency", "24", "--timeout-keep-alive", "5", "--log-level", settings.log_level,
    ])


if __name__ == "__main__":
    main()
