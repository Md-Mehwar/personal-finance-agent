"""Run the direct Neon migration interactively, without storing the URI in the environment."""

import logging
import re
import sys
import warnings
from getpass import GetPassWarning, getpass

from alembic.util import CommandError
from sqlalchemy.exc import DBAPIError

from app.deploy import migrate_and_check

SQL_ERRORS = {
    "28P01": "Password authentication failed. Check the Neon role and regenerate the direct URI.",
    "28000": "Database authentication failed. Check the selected Neon role and endpoint.",
    "3D000": "The selected database does not exist.",
    "3F000": "The target schema does not exist.",
    "42501": "Insufficient privileges. Use the schema owner with permission to alter existing tables.",
    "25006": "The database connection is read-only. Select the writable Neon branch.",
    "55P03": "A migration or schema lock timed out. Wait for the other operation to finish.",
    "40P01": "PostgreSQL detected a deadlock. Retry after other schema changes finish.",
    "42P07": "A table already exists. Check the database and Alembic revision before retrying.",
    "42701": "A column already exists. Check the database and Alembic revision before retrying.",
    "42P01": "A required table is missing. Check the database and Alembic revision.",
}
SAFE_REASONS = {
    "certificate verify failed": "TLS certificate verification failed. Check the trusted CA bundle and endpoint.",
    "certificate verification failed": "TLS certificate verification failed. Check the trusted CA bundle and endpoint.",
    "does not match host name": "TLS hostname verification failed. Use the original Neon hostname.",
    "root certificate file": "The trusted CA bundle could not be read.",
    "channel binding": "The server could not establish required SCRAM channel binding.",
    "could not translate host name": "DNS could not resolve the Neon endpoint.",
    "nodename nor servname provided": "DNS could not resolve the Neon endpoint.",
    "name or service not known": "DNS could not resolve the Neon endpoint.",
    "connection refused": "The PostgreSQL connection was refused.",
    "timeout expired": "The connection timed out. Check network access and Neon availability.",
    "timed out": "The connection timed out. Check network access and Neon availability.",
    "password authentication failed": SQL_ERRORS["28P01"],
    "could not locate revision": "The database contains a revision absent from this checkout.",
    "can't locate revision": "The database contains a revision absent from this checkout.",
    "multiple head revisions": "Alembic found multiple migration heads.",
    "use the direct neon connection": "Connection pooling is enabled. Select the direct Neon URI.",
    "the role needs usage": "The role needs USAGE on the target schema.",
    "the role needs create": "The role needs CREATE on the target schema.",
    "the database connection is read-only": SQL_ERRORS["25006"],
    "missing application tables": "Schema verification found missing application tables.",
    "missing ownership constraints": "Schema verification found missing foreign keys.",
    "missing application indexes": "Schema verification found missing indexes.",
    "database revision differs": "The database revision differs from Alembic head.",
    "no alembic head found": "The Alembic migration directory is missing a head revision.",
}


def diagnostic(error: Exception) -> str:
    # Database errors can contain passwords, SQL parameters, hostnames and account names.
    # Only emit known reason strings and a validated SQLSTATE, never exception text.
    cause = error.orig if isinstance(error, DBAPIError) else error
    state = getattr(cause, "sqlstate", None)
    label = type(cause).__name__
    if isinstance(state, str) and re.fullmatch(r"[A-Z0-9]{5}", state):
        label += f" (SQLSTATE {state})"
        if state in SQL_ERRORS:
            return f"{label}. {SQL_ERRORS[state]}"
    message = str(cause).lower()
    for match, reason in SAFE_REASONS.items():
        if match in message:
            return f"{label}. {reason}"
    if isinstance(cause, ValueError):
        return f"{label}. Enter the direct PostgreSQL URI with TLS parameters from Neon Connect."
    if isinstance(cause, CommandError):
        return f"{label}. Check the Alembic configuration and migration revision."
    return f"{label}. Check the database connection and migration configuration."


def main():
    if not sys.stdin.isatty():
        raise SystemExit("Run this command in a private interactive terminal.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            direct = getpass("Direct Neon PostgreSQL URI (hidden): ").strip()
    except (GetPassWarning, EOFError, OSError, KeyboardInterrupt):
        raise SystemExit("Hidden input unavailable or cancelled. Use an interactive terminal.") from None
    if not direct:
        raise SystemExit("A direct Neon connection is required.")
    if direct.startswith("psql "):
        raise SystemExit("Copy only the PostgreSQL URI from Neon Connect, without the psql command.")
    logging.disable(logging.CRITICAL)
    try:
        migrate_and_check(direct)
    except Exception as error:
        raise SystemExit(f"Migration failed. {diagnostic(error)}") from None


if __name__ == "__main__":
    main()
