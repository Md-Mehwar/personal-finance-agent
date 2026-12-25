import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import psycopg
import pytest
from sqlalchemy.exc import OperationalError

from app import migrate
from app.deploy import migrate_and_check

DIRECT = "postgresql://fixture:private-placeholder@ep-example.neon.tech/test?sslmode=require&channel_binding=require"


@pytest.mark.parametrize(("message", "expected"), [
    ("certificate verify failed", "TLS certificate verification failed"),
    ("certificate does not match host name", "TLS hostname verification failed"),
    ("channel binding failed", "SCRAM channel binding"),
    ("could not translate host name", "DNS"),
    ("password authentication failed", "Password authentication failed"),
    ("timeout expired", "timed out"),
    ("unexpected driver diagnostic", "OperationalError"),
])
def test_diagnostics_exclude_driver_input(message, expected):
    cause = psycopg.OperationalError(f"{message} {DIRECT}")
    wrapped = OperationalError("SELECT private_value", {"secret": "private-placeholder"}, cause)
    result = migrate.diagnostic(wrapped)
    assert expected in result
    assert all(part not in result for part in ("private-placeholder", "private_value", "ep-example", "fixture"))


def test_sqlstate_diagnostics_are_safe():
    error = psycopg.errors.InsufficientPrivilege(DIRECT)
    result = migrate.diagnostic(error)
    assert "SQLSTATE 42501" in result and "Insufficient privileges" in result
    assert "private-placeholder" not in result


@pytest.mark.parametrize(("uri", "expected"), [
    (DIRECT.replace("ep-example", "ep-example-pooler"), "Connection pooling is enabled"),
    (DIRECT.replace("sslmode=require", "sslmode=disable"), "TLS parameters"),
    ("psql '" + DIRECT + "'", "Copy only the PostgreSQL URI"),
    ("sqlite:///./finance.db", "TLS parameters"),
])
def test_migration_refuses_unsafe_input_before_connecting(uri, expected, monkeypatch, capsys):
    monkeypatch.setattr(migrate.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(migrate, "getpass", lambda prompt: uri)
    with patch("app.deploy.create_engine") as connect, patch("logging.disable"):
        with pytest.raises(SystemExit) as failure:
            migrate.main()
        connect.assert_not_called()
    assert expected in str(failure.value)
    captured = capsys.readouterr()
    output = str(failure.value) + captured.err + captured.out
    assert "private-placeholder" not in output and "ep-example" not in output


def test_direct_migration_keeps_secret_out_of_environment(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./finance.db")
    monkeypatch.setattr(migrate.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(migrate, "getpass", lambda prompt: DIRECT)
    with patch("app.migrate.migrate_and_check") as run, patch("logging.disable"):
        migrate.main()
        run.assert_called_once_with(DIRECT)
    assert os.environ["DATABASE_URL"] == "sqlite:///./finance.db"
    assert not Path("finance.db").exists()


def test_noninteractive_terminal_refuses_input(monkeypatch):
    monkeypatch.setattr(migrate.sys, "stdin", SimpleNamespace(isatty=lambda: False))
    with patch("app.migrate.getpass") as prompt:
        with pytest.raises(SystemExit, match="interactive terminal"):
            migrate.main()
        prompt.assert_not_called()


def test_production_migration_uses_only_a_verified_connection(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DATABASE_URL", "sqlite:///./finance.db")
    with patch("app.deploy.create_engine") as connect:
        connect.side_effect = psycopg.OperationalError("certificate verify failed")
        with pytest.raises(psycopg.OperationalError):
            migrate_and_check(DIRECT)
        url = connect.call_args.args[0]
        assert url.query["sslmode"] == "verify-full" and url.query["channel_binding"] == "require"
        assert Path(url.query["sslrootcert"]).is_file()
        assert connect.call_args.kwargs["hide_parameters"]
    assert not Path("finance.db").exists()
