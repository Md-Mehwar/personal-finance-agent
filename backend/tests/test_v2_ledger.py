from fastapi.testclient import TestClient
import pytest

from app.services.ledger import budget_status
from tests.conftest import add_expense, csrf, register


@pytest.fixture
def signed_in(client):
    register(client, "ledger@example.com")
    return client


def write(client, method, url, data=None, key="ledger-test-key"):
    return client.request(method, url, json=data, headers={"X-CSRF-Token": csrf(client), "Idempotency-Key": key})


def test_income_crud_filtering_and_ownership(signed_in):
    client = signed_in
    payload = {"description": "July payroll", "amount": "1700.05", "income_date": "2024-07-05",
               "category": "Salary", "notes": "Pay period"}
    saved = write(client, "POST", "/api/income", payload)
    assert saved.status_code == 201, saved.text
    record = saved.json()
    assert record["amount_paise"] == 170005
    assert write(client, "POST", "/api/income", payload).json()["id"] == record["id"]
    assert write(client, "POST", "/api/income", {**payload, "amount": "1700.06"}).status_code == 409
    assert write(client, "POST", "/api/income", {**payload, "category": "Shopping"}, key="invalid-category").status_code == 422
    add_expense(client, date="2024-07-09")
    response = client.get("/api/transactions", params={"page_size": 1, "sort": "highest"})
    assert response.json()["total"] == 2
    assert response.json()["items"][0]["id"] == record["id"]
    assert client.get("/api/transactions", params={"sort": "highest", "page_size": 1, "page": 2}).json()["items"][0]["kind"] == "expense"
    matches = client.get("/api/income", params={"search": "PAY", "category": "Salary", "minimum": "1500", "start": "2024-07-01"}).json()
    assert len(matches["items"]) == 1
    assert client.get("/api/transactions", params={"minimum": 10, "maximum": 5}).status_code == 422
    with TestClient(client.app) as other:
        register(other, "another-ledger@example.com")
        assert other.get("/api/transactions").json()["total"] == 0
        url = f"/api/income/{record['id']}"
        assert other.get(url).status_code == 404
        assert write(other, "PUT", url, payload).status_code == 404
        assert write(other, "DELETE", url).status_code == 404
    assert write(client, "PUT", url, {**payload, "amount": "1800.01"}).json()["amount_paise"] == 180001
    assert write(client, "DELETE", url).status_code == 204
    assert client.get("/api/income").json()["total"] == 0


@pytest.mark.parametrize(("spent", "status"), [(7999, "normal"), (8000, "approaching"), (9999, "approaching"), (10000, "reached"), (10001, "exceeded")])
def test_exact_budget_boundaries(spent, status):
    assert budget_status(spent, 10000) == status


def test_budgets_follow_expense_edits_and_deletion(signed_in):
    client = signed_in
    budget = {"month": "2024-07", "category": "Overall", "amount": "100"}
    saved = write(client, "POST", "/api/budgets", budget)
    assert saved.status_code == 201
    assert write(client, "POST", "/api/budgets", budget).status_code == 409
    assert write(client, "POST", "/api/budgets", {**budget, "category": "Food and Dining"}).status_code == 201
    expense = add_expense(client, amount="80", date="2024-07-01")
    url = f"/api/expenses/{expense['id']}"
    budgets = "/api/budgets?month=2024-07"
    assert {item["status"] for item in client.get(budgets).json()} == {"approaching"}
    edit = {"description": "Lunch", "amount": "101.05", "expense_date": "2024-07-01", "category": "Other"}
    with TestClient(client.app) as other:
        register(other, "budget-isolation@example.com")
        assert other.get(budgets).json() == []
        assert write(other, "PUT", f"/api/budgets/{saved.json()['id']}", budget).status_code == 404
        assert write(other, "PUT", url, edit).status_code == 404
        assert write(other, "DELETE", url).status_code == 404
    assert write(client, "PUT", url, edit).status_code == 200
    figures = {item["category"]: item for item in client.get(budgets).json()}
    assert figures["Overall"]["exceeded_paise"] == 105
    assert figures["Food and Dining"]["spent_paise"] == 0
    assert write(client, "DELETE", url).status_code == 204
    assert client.get("/api/stats/monthly?month=2024-07").json()["total_paise"] == 0
    assert write(client, "DELETE", f"/api/budgets/{saved.json()['id']}").status_code == 204
