"""Run explicitly from backend/ with a direct Neon URL entered in a private terminal."""

import os
from getpass import getpass
from sys import stdin


def main():
    if not stdin.isatty():
        raise SystemExit("Run this command in a private interactive terminal.")
    direct = getpass("Direct Neon PostgreSQL URI (hidden): ").strip()
    if not direct:
        raise SystemExit("A direct Neon connection is required.")
    # Override any developer .env before importing modules that initialize an engine.
    os.environ.update(
        APP_ENV="production", PFA_DEPLOYMENT="render", DATABASE_URL=direct,
        COOKIE_SECURE="true", HEALTH_ONLY="true", AI_ENABLED="false",
        BACKEND_URL="https://migration.invalid", FRONTEND_ORIGIN="",
    )
    try:
        from app.deploy import migrate_and_check

        migrate_and_check()
    except Exception:
        raise SystemExit("Migration failed. Check the direct Neon connection, permissions and revision.") from None


if __name__ == "__main__":
    main()
