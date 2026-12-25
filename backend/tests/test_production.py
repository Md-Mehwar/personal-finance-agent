from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta

import certifi
import pytest
from fastapi import HTTPException
from sqlalchemy import select
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.engine import make_url

from app.agent.memory import execution, reserve
from app.core.config import Settings
from app.core.security import utc_now
from app.models.agent import AgentSlot
from app.core.database import get_db
from app.main import app, create_app
from tests.conftest import csrf, register

ORIGIN = "https://portfolio.example.com"
BACKEND = "https://service.example.com"
PROXY = "x" * 64


def production_settings(**changes):
    values = {
        "app_env": "production",
        "cookie_secure": True,
        "database_url": "postgresql://test:placeholder@ep-example.neon.tech/test?sslmode=require",
        "backend_url": BACKEND,
        "frontend_origin": ORIGIN,
        "pfa_proxy_secret": PROXY,
        "ai_provider": "gemini",
        "ai_enabled": False,
    }
    return Settings(**(values | changes))


@pytest.mark.parametrize("changes", [
    {"cookie_secure": False}, {"database_url": "sqlite:///./finance.db"},
    {"database_url": "postgresql://user:example@ep-example.neon.tech/db?sslmode=disable"},
    {"backend_url": "http://service.example.com"}, {"frontend_origin": "*"},
    {"frontend_origin": ORIGIN + "/path"}, {"pfa_proxy_secret": "short"},
    {"ai_enabled": True, "gemini_api_key": ""}, {"ai_enabled": True, "ai_provider": "mock"},
    {"log_level": "debug"},
])
def test_unsafe_production_settings_fail_closed(changes):
    with pytest.raises(ValidationError):
        production_settings(**changes)


def test_neon_tls_is_verified():
    settings = production_settings()
    url = make_url(settings.database_url)
    assert url.drivername == "postgresql+psycopg"
    assert url.query["sslmode"] == "verify-full"
    assert url.query["sslrootcert"] == certifi.where()
    assert url.query["channel_binding"] == "require"
    assert "placeholder" not in repr(settings)


@pytest.fixture
def hosted(client, monkeypatch):
    def make(**changes):
        settings = production_settings(**changes)
        monkeypatch.setattr("app.main.get_settings", lambda: settings)
        monkeypatch.setattr("app.services.rate_limit.get_settings", lambda: settings)
        monkeypatch.setattr("app.api.auth.get_settings", lambda: settings)
        monkeypatch.setattr("app.api.deps.get_settings", lambda: settings)
        service = create_app()
        service.dependency_overrides[get_db] = app.dependency_overrides[get_db]
        return TestClient(service, base_url=BACKEND, headers={
            "Origin": ORIGIN, "X-PFA-Proxy": PROXY, "X-PFA-Client-IP": "192.0.2.7",
        })
    return make


def test_health_only_blocks_registration_and_keeps_probe_open(hosted):
    with hosted(health_only=True, frontend_origin="", pfa_proxy_secret=None) as api:
        api.headers.clear()
        assert api.get("/api/health").json() == {"status": "ok"}
        assert api.get("/api/auth/csrf").status_code == 403
        assert api.post("/api/auth/register").status_code == 403
        assert api.get("/docs").status_code == 403


def test_production_auth_requires_proxy_origin_csrf_and_session(hosted):
    with hosted() as api:
        assert api.get("/api/auth/me").status_code == 401
        assert api.get("/api/auth/me", headers={"X-PFA-Proxy": "", "X-Forwarded-For": "192.0.2.1"}).status_code == 403
        assert api.get("/api/auth/csrf", headers={"X-PFA-Proxy": ""}).status_code == 403
        assert api.get("/api/auth/csrf", headers={"Host": "other.example.com"}).status_code == 400
        assert api.get("/api/auth/csrf", headers={"X-PFA-Client-IP": "invalid"}).status_code == 403
        assert api.get("/api/auth/csrf", headers={"Origin": "https://foreign.example.com"}).status_code == 403
        result = api.get("/api/auth/csrf")
        assert result.headers["cache-control"] == "private, no-store"
        assert result.headers["x-request-id"]
        assert "access-control-allow-origin" not in result.headers
        token = result.json()["csrf_token"]
        payload = {"name": "Demo", "email": "example@example.com", "password": "synthetic-password", "demo_confirmed": True}
        assert api.post("/api/auth/register", json=payload).status_code == 403
        assert api.post("/api/auth/register", json=payload | {"demo_confirmed": False},
                        headers={"X-CSRF-Token": token}).status_code == 422
        response = api.post("/api/auth/register", json=payload, headers={"X-CSRF-Token": token})
        assert response.status_code == 201
        cookies = response.headers.get_list("set-cookie")
        assert len(cookies) == 2
        for cookie in cookies:
            assert cookie.startswith("__Host-")
            assert all(flag in cookie for flag in ("Secure", "HttpOnly", "Path=/", "SameSite=strict"))
            assert "Domain=" not in cookie
        assert api.get("/api/auth/me").status_code == 200
        assert api.get("/api/auth/me", headers={"X-PFA-Proxy": "invalid"}).status_code == 403
        assert api.post("/api/auth/logout", headers={"X-CSRF-Token": token}).status_code == 403
        assert api.post("/api/auth/logout", headers={"X-CSRF-Token": csrf(api)}).status_code == 200
        assert api.get("/api/auth/me").status_code == 401


def test_registration_abuse_limits_survive_new_process(hosted):
    for number in range(5):
        with hosted() as api:
            response = api.post("/api/auth/register", json={
                "name": "Demo", "email": f"demo{number}@example.com", "password": "synthetic-password",
                "demo_confirmed": True,
            }, headers={"X-CSRF-Token": csrf(api), "X-Forwarded-For": f"192.0.2.{number}"})
            assert response.status_code == (201 if number < 4 else 429)


def test_execution_cap_and_recovery(client):
    settings = Settings(agent_max_concurrent=1)
    with contextmanager(app.dependency_overrides[get_db])() as db:
        with execution(db, settings):
            with pytest.raises(HTTPException) as blocked:
                with execution(db, settings):
                    pass
            assert blocked.value.status_code == 429
        db.add(AgentSlot(slot=0, lease="abandoned", expires_at=utc_now() - timedelta(seconds=1)))
        db.commit()
        with execution(db, settings):
            assert db.get(AgentSlot, 0).lease != "abandoned"
        assert not db.scalar(select(AgentSlot))


def test_global_budget_is_shared_between_accounts(client):
    owners = [register(client, f"budget-{n}@example.com")["id"] for n in range(2)]
    settings = Settings(agent_global_daily_calls=1)

    def attempt(owner):
        with contextmanager(app.dependency_overrides[get_db])() as db:
            try:
                reserve(db, owner, settings)
            except HTTPException as error:
                return error.status_code
            return 200

    with contextmanager(app.dependency_overrides[get_db])() as db:
        postgres = db.get_bind().dialect.name == "postgresql"
    if postgres:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, owners))
    else:
        results = list(map(attempt, owners))
    assert sorted(results) == [200, 429]
