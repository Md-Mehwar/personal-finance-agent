from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models.account_tools import SampleLedger
from app.models.agent import Conversation
from app.models.expense import Expense
from app.models.ledger import Budget, Income
from app.models.planning import SavingsGoal
from app.models.user import User
from app.core.database import get_db
from app.main import app
from tests.conftest import add_expense, csrf, register


def test_sample_data_requires_confirmation_and_stays_private(client):
    owner = register(client, "owner@example.com")
    assert client.get("/api/settings").json()["sample_available"]
    headers = {"X-CSRF-Token": csrf(client)}
    path = "/api/settings/sample"
    assert client.post(path, json={"confirm": True}).status_code == 403
    assert client.post(path, json={"confirm": False}, headers=headers).status_code == 422
    assert client.post(path, json={"confirm": True}, headers=headers).status_code == 204
    assert client.get("/api/transactions").json()["total"] == 4
    assert client.post(path, json={"confirm": True}, headers=headers).status_code == 409
    assert not client.get("/api/settings").json()["sample_available"]
    assert client.post("/api/agent/conversations", headers=headers, json={"title": "Example"}).status_code == 201
    with TestClient(client.app) as other:
        second = register(other, "other@example.com")
        assert other.get("/api/transactions").json()["total"] == 0
        add_expense(other)
        assert other.post(path, json={"confirm": True}, headers={"X-CSRF-Token": csrf(other)}).status_code == 409

        payload = {"password": "long-test-password", "confirm": True}
        assert client.request("DELETE", "/api/settings/account", json=payload).status_code == 403
        assert client.request("DELETE", "/api/settings/account", headers=headers,
                              json=payload | {"password": "wrong"}).status_code == 403
        assert client.request("DELETE", "/api/settings/account", headers=headers, json=payload).status_code == 204
        assert client.get("/api/auth/me").status_code == 401
        assert other.get("/api/auth/me").json()["id"] == second["id"]
        assert other.get("/api/transactions").json()["total"] == 1
    session = app.dependency_overrides[get_db]()
    db = next(session)
    try:
        assert db.get(User, owner["id"]) is None
        for model in (SampleLedger, Expense, Income, Budget, SavingsGoal, Conversation):
            assert not db.scalar(select(model).where(model.user_id == owner["id"]))
    finally:
        session.close()
