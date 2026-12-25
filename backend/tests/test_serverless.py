import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.core.config import Settings, get_settings
from app.core.database import _make_engine, get_db
from app.main import app, create_app
from tests.conftest import csrf

ORIGIN = "https://portfolio.example.com"
POOLED = "postgresql://test:placeholder@ep-example-pooler.neon.tech/test?sslmode=require"
APP_ENV = {
    "APP_ENV": "production", "PFA_DEPLOYMENT": "vercel", "VERCEL_ENV": "production",
    "VERCEL_PROJECT_PRODUCTION_URL": "portfolio.example.com", "FRONTEND_ORIGIN": ORIGIN,
    "BACKEND_URL": "", "DATABASE_URL": POOLED, "COOKIE_SECURE": "true",
    "AI_PROVIDER": "mock", "AI_ENABLED": "true", "GEMINI_API_KEY": "", "PFA_PROXY_SECRET": "",
}
HEADERS = {"Origin": ORIGIN, "X-Forwarded-Proto": "https", "X-Vercel-Forwarded-For": "192.0.2.8"}


def test_function_import_is_offline_and_rejects_missing_configuration():
    root = Path(__file__).resolve().parents[2]
    for changes, expected in [
        ({"FRONTEND_ORIGIN": ""}, 0), ({"VERCEL_ENV": "preview"}, 1),
        ({"DATABASE_URL": ""}, 1), ({"APP_ENV": "development"}, 1),
        ({"COOKIE_SECURE": "false"}, 1), ({"PFA_DEPLOYMENT": ""}, 1),
    ]:
        result = subprocess.run(
            [sys.executable, "-c", "from api.finance import app; assert app.version == '4.1.0'"],
            cwd=root, env=os.environ | APP_ENV | changes, capture_output=True, timeout=30,
        )
        assert result.returncode == expected
        assert b"placeholder" not in result.stderr


@pytest.fixture
def serverless(client, monkeypatch):
    for name, value in APP_ENV.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    service = create_app()
    service.dependency_overrides[get_db] = app.dependency_overrides[get_db]
    with TestClient(service, base_url=ORIGIN, headers=HEADERS) as api:
        yield api


def test_pooled_tls_and_serverless_limits(serverless):
    settings = get_settings()
    url = make_url(settings.database_url)
    assert url.query["sslmode"] == "verify-full"
    assert url.query["channel_binding"] == "require"
    assert url.query["sslrootcert"] == "system"
    assert settings.allowed_hosts == ["portfolio.example.com"]
    for changes in [
        {"database_url": POOLED.replace("-pooler", "")}, {"backend_url": "https://other.example.com"},
        {"frontend_origin": ""}, {"gemini_api_key": "example"}, {"agent_timeout_seconds": 90},
        {"csv_max_bytes": 4_500_000},
    ]:
        with pytest.raises(ValidationError):
            Settings(**changes)


def test_vercel_routes_and_origin_checks(serverless):
    assert serverless.get("/api/finance?__pfa_path=health").json() == {"status": "ok"}
    assert serverless.get("/api/finance?__pfa_path=../docs").status_code == 403
    assert serverless.get("/api/auth/csrf", headers={"Host": "preview.example.com"}).status_code == 400
    for headers in [
        {"Origin": "https://other.example.com"}, {"X-Forwarded-Proto": "http"},
        {"X-Vercel-Forwarded-For": "", "X-Forwarded-For": "192.0.2.8"},
        {"X-Vercel-Forwarded-For": "192.0.2.8,192.0.2.9"}, {"Sec-Fetch-Site": "cross-site"},
    ]:
        assert serverless.get("/api/auth/csrf", headers=headers).status_code == 403
    assert serverless.get("/api/auth/me").status_code == 401
    assert serverless.get("/api/ready").status_code == 503


def create_demo(api, email):
    token = csrf(api)
    body = {"email": email, "password": "synthetic-password", "name": "Visitor", "demo_confirmed": True}
    response = api.post("/api/finance?__pfa_path=auth/register", json=body, headers={"X-CSRF-Token": token})
    assert response.status_code == 201
    assert response.headers["cache-control"] == "private, no-store"
    cookies = response.headers.get_list("set-cookie")
    assert len(cookies) == 2
    assert all(cookie.startswith("__Host-") and "Domain=" not in cookie for cookie in cookies)
    assert all(all(flag in cookie for flag in ("HttpOnly", "Secure", "SameSite=strict", "Path=/")) for cookie in cookies)
    return response.headers["x-csrf-token"]


def test_secure_session_isolation_and_approval_replay(serverless):
    token = create_demo(serverless, "first@example.com")
    assert serverless.post("/api/settings/sample", json={"confirm": True}).status_code == 403
    headers = {"X-CSRF-Token": token}
    assert serverless.post("/api/settings/sample", json={"confirm": True}, headers=headers).status_code == 204
    conversation = serverless.post("/api/agent/conversations", headers=headers, json={"title": "Demo"}).json()["id"]
    turn = serverless.post(f"/api/agent/conversations/{conversation}/messages", headers=headers,
                           json={"text": "I spent ₹20 on lunch today."})
    assert turn.status_code == 200
    approval = turn.json()["approval"]["id"]
    path = f"/api/agent/approvals/{approval}/decision"
    with TestClient(serverless.app, base_url=ORIGIN, headers=HEADERS) as other:
        other_token = create_demo(other, "second@example.com")
        assert other.get("/api/transactions").json()["total"] == 0
        assert other.get(f"/api/agent/conversations/{conversation}").status_code == 404
        assert other.post(path, json={"decision": "approve"}, headers={"X-CSRF-Token": other_token}).status_code == 404
    for _ in range(2):
        assert serverless.post(path, json={"decision": "approve"}, headers=headers).json()["status"] == "completed"
    assert serverless.get("/api/transactions").json()["total"] == 5
    assert serverless.post("/api/auth/logout", headers=headers).status_code == 200
    assert serverless.get("/api/auth/me").status_code == 401


def test_serverless_pool_releases_connections_after_rollback():
    test_url = os.environ.get("PFA_TEST_POSTGRES_URL")
    if not test_url:
        pytest.skip("Pool lifecycle requires PostgreSQL")
    engine = _make_engine(test_url, serverless=True)
    try:
        assert engine.pool.size() == 1
        with engine.connect() as connection:
            pid = connection.scalar(text("SELECT pg_backend_pid()"))
        assert engine.pool.checkedout() == 0
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT pg_backend_pid()")) == pid
            assert connection.connection.driver_connection.prepare_threshold is None
        assert engine.pool.checkedout() == 0
    finally:
        engine.dispose()
