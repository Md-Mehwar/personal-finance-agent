import os
from collections.abc import Generator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.schema import CreateSchema, DropSchema

from app.core.config import get_settings
from app.core.database import Base, enable_sqlite_foreign_keys, get_db
from app.main import app
from app.services.rate_limit import limiter


@pytest.fixture(autouse=True)
def test_settings(monkeypatch):
    for key, value in {
        "AI_PROVIDER": "mock",
        "GEMINI_API_KEY": "",
        "APP_ENV": "test",
        "APP_TIMEZONE": "Asia/Kolkata",
        "COOKIE_SECURE": "false",
        "CSRF_COOKIE_NAME": "pfa_csrf",
        "SESSION_COOKIE_NAME": "pfa_session",
    }.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    test_url = os.environ.get("PFA_TEST_POSTGRES_URL")
    schema = None
    if test_url:
        if make_url(test_url).drivername != "postgresql+psycopg":
            pytest.fail("PFA_TEST_POSTGRES_URL requires a PostgreSQL Psycopg URL")
        schema = f"pfa_test_{uuid4().hex}"
        engine = create_engine(test_url, connect_args={"options": f"-c search_path={schema}"})
        with engine.begin() as connection:
            connection.execute(CreateSchema(schema))
    else:
        engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        event.listen(engine, "connect", enable_sqlite_foreign_keys)
    TestSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    def override_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    try:
        Base.metadata.create_all(bind=engine)
        app.dependency_overrides[get_db] = override_db
        limiter.clear()
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)
        if schema:
            with engine.begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))
        engine.dispose()


def csrf(client: TestClient) -> str:
    return client.get("/api/auth/csrf").json()["csrf_token"]


def register(client: TestClient, email: str, name: str = "Test Person") -> dict:
    token = csrf(client)
    response = client.post(
        "/api/auth/register",
        headers={"X-CSRF-Token": token},
        json={"name": name, "email": email, "password": "long-test-password"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def add_expense(
    client: TestClient,
    *,
    amount: str = "125.50",
    date: str = "2024-12-01",
    description: str = "Lunch at restaurant",
    category: str = "Food and Dining",
    key: str = "expense-key-0001",
) -> dict:
    token = csrf(client)
    response = client.post(
        "/api/expenses",
        headers={"X-CSRF-Token": token, "Idempotency-Key": key},
        json={"description": description, "amount": amount, "expense_date": date, "category": category},
    )
    assert response.status_code == 201, response.text
    return response.json()


def ask(client: TestClient, message: str, **extra):
    return client.post(
        "/api/chat",
        headers={"X-CSRF-Token": csrf(client)},
        json={"message": message, **extra},
    )
