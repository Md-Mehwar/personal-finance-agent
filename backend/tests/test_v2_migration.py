from pathlib import Path
import os
import subprocess
import sys
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema


@pytest.mark.parametrize("start_revision", ["0002_remove_email_index", "0005"])
def test_upgrade_preserves_existing_records(tmp_path, start_revision):
    postgres = os.environ.get("PFA_TEST_POSTGRES_URL")
    admin = None
    schema = None
    if postgres:
        base = make_url(postgres)
        assert base.drivername == "postgresql+psycopg"
        schema = f"pfa_upgrade_{uuid4().hex}"
        admin = create_engine(base)
        with admin.begin() as conn:
            conn.execute(CreateSchema(schema))
        url = base.update_query_dict({"options": f"-csearch_path={schema}"})
    else:
        url = make_url(f"sqlite:///{tmp_path / 'upgrade.sqlite3'}")
    engine = create_engine(url)
    env = {**os.environ, "DATABASE_URL": url.render_as_string(hide_password=False)}
    backend = Path(__file__).resolve().parents[1]

    def alembic(*args):
        subprocess.run([sys.executable, "-m", "alembic", *args], cwd=backend, env=env, check=True)

    try:
        alembic("upgrade", start_revision)
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO users (id, name, email, password_hash, created_at) "
                              "VALUES ('fixture-user', 'Upgrade Fixture', 'upgrade@example.com', 'test-hash', '2024-01-01')"))
            conn.execute(text("INSERT INTO sessions (id, user_id, token_hash, csrf_hash, created_at, expires_at) "
                              "VALUES ('fixture-session', 'fixture-user', 'token-test-hash', 'csrf-test-hash', '2024-01-01', '2024-01-08')"))
            conn.execute(text("INSERT INTO expenses (id, user_id, description, amount_paise, expense_date, category, created_at) "
                              "VALUES ('fixture-expense', 'fixture-user', 'Original fixture', 12550, '2024-01-01', 'Other', '2024-01-01')"))
            if start_revision == "0005":
                conn.execute(text("INSERT INTO incomes (id, user_id, description, amount_paise, income_date, category, created_at, updated_at) "
                                  "VALUES ('fixture-income', 'fixture-user', 'Synthetic salary', 2500000, '2024-01-01', 'Salary', '2024-01-01', '2024-01-01')"))
                conn.execute(text("INSERT INTO budgets (id, user_id, month, category, amount_paise, created_at, updated_at) "
                                  "VALUES ('fixture-budget', 'fixture-user', '2024-01', 'Overall', 100000, '2024-01-01', '2024-01-01')"))
        alembic("upgrade", "head")
        alembic("upgrade", "head")
        alembic("check")
        with engine.connect() as conn:
            assert conn.execute(text("SELECT email FROM users")).scalar_one() == "upgrade@example.com"
            assert conn.execute(text("SELECT user_id FROM sessions")).scalar_one() == "fixture-user"
            assert conn.execute(text("SELECT description, amount_paise, updated_at FROM expenses")).one() == ("Original fixture", 12550, None)
            if start_revision == "0005":
                assert conn.execute(text("SELECT amount_paise FROM incomes")).scalar_one() == 2500000
                assert conn.execute(text("SELECT amount_paise FROM budgets")).scalar_one() == 100000
            assert conn.execute(text("SELECT count(*) FROM agent_conversations")).scalar_one() == 0
    finally:
        engine.dispose()
        if admin and schema:
            with admin.begin() as conn:
                conn.execute(DropSchema(schema, cascade=True))
            admin.dispose()
