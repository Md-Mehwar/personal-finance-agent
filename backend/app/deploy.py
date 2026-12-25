"""Render Free startup. Validate configuration and finish migrations before accepting traffic."""

import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Connection, make_url
from sqlalchemy.pool import NullPool

from app.core.base import Base
from app.core.config import Settings, get_settings


def verify_schema(connection: Connection, expected: str) -> None:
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
    if revision != expected:
        raise RuntimeError("Database revision differs from Alembic head.")


def migrate_and_check(direct_url: str | None = None):
    if direct_url is None:
        settings = get_settings()
        if not settings.production or settings.serverless:
            raise RuntimeError("Use a direct production connection for migrations.")
        direct_url = settings.database_url
    url = make_url(Settings.production_database_url(direct_url))
    if "-pooler." in url.host:
        raise ValueError("Use the direct Neon connection for startup migrations.")

    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    head = ScriptDirectory.from_config(config).get_current_head()
    if not head:
        raise RuntimeError("No Alembic head found.")
    engine = create_engine(
        url, poolclass=NullPool, hide_parameters=True,
        connect_args={"connect_timeout": 15, "prepare_threshold": None},
    )
    try:
        with engine.begin() as connection:
            # The same transaction holds the advisory lock through schema verification.
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
            verify_schema(connection, head)
    finally:
        engine.dispose()
    print(f"Database ready at revision {head}.", flush=True)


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
