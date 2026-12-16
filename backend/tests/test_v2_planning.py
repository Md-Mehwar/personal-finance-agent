from datetime import date
from concurrent.futures import ThreadPoolExecutor
import os

import pytest
from fastapi.testclient import TestClient

from app.services.ledger import percentage
from app.services.planning import next_occurrence
from tests.conftest import add_expense, register
from tests.test_v2_ledger import write


@pytest.mark.parametrize(("start", "frequency", "after", "expected"), [
    (date(2024, 1, 31), "monthly", date(2024, 1, 31), date(2024, 2, 29)),
    (date(2024, 1, 31), "monthly", date(2024, 2, 29), date(2024, 3, 31)),
    (date(2024, 1, 31), "quarterly", date(2024, 4, 30), date(2024, 7, 31)),
    (date(2024, 2, 29), "yearly", date(2027, 2, 28), date(2028, 2, 29)),
    (date(2024, 1, 1), "weekly", date(2024, 2, 1), date(2024, 2, 5)),
    (date.max, "weekly", date.max, None),
])
def test_schedule_arithmetic(start, frequency, after, expected):
    assert next_occurrence(start, frequency, after) == expected


def test_summaries_match_saved_records_and_zero_baseline(client):
    register(client, "insight@example.com")
    income = {"description": "Project fee", "category": "Freelance", "amount": "100.01", "income_date": "2024-12-01"}
    assert write(client, "POST", "/api/income", income).status_code == 201
    add_expense(client, amount="37.26", date="2024-12-31")
    overview = client.get("/api/overview?month=2024-12").json()
    overview_summary = overview["summary"]
    assert overview_summary["net_savings_paise"] == 6275
    assert overview_summary["savings_rate"] == 62.74
    assert overview_summary["highest_spending_day"]["date"] == "2024-12-31"
    assert overview_summary["average_daily_paise"] == 120
    assert overview["comparison"]["expense_change_percent"] is None
    assert overview["summary"]["category_totals"] == {"Food and Dining": 3726}
    assert overview["trend"][-1]["expense_paise"] == 3726
    analytic = client.get("/api/analytics?period=year&year=2024").json()
    assert analytic["summary"]["expense_paise"] == 3726
    assert len(analytic["trend"]) == 12
    assert client.get("/api/analytics?period=custom&start=2024-12-31&end=2024-01-01").status_code == 422
    assert client.get("/api/overview?month=2024-11").json()["summary"]["savings_rate"] is None
    assert percentage(-125, 1000) == -12.5
    add_expense(client, amount="20.00", date="2024-11-28", key="prior-food")
    month = client.get("/api/analytics?month=2024-12").json()
    assert month["comparison"]["current_categories"] == {"Food and Dining": 3726}
    assert month["comparison"]["previous_categories"] == {"Food and Dining": 2000}
    assert any("increased by 86.3%" in message for message in month["insights"])


def test_goal_contributions_are_editable_and_separate_from_expenses(client):
    register(client, "goals@example.com")
    original = {"name": "Emergency fund", "target": "250.00", "target_date": "2090-06-30", "initial": "50"}
    result = write(client, "POST", "/api/goals", original)
    assert result.status_code == 201, result.text
    goal = result.json()
    assert goal["saved_paise"] == 5000
    assert goal["progress_percent"] == 20
    assert goal["suggested_monthly_paise"] > 0
    path = f"/api/goals/{goal['id']}/contributions"
    payload = {"date": "2024-12-02", "amount": "192.25"}
    contribution = write(client, "POST", path, payload)
    assert contribution.status_code == 201
    assert write(client, "POST", path, payload).json()["id"] == contribution.json()["id"]
    assert client.get("/api/goals").json()[0]["remaining_paise"] == 775
    assert client.get("/api/stats/monthly?month=2024-12").json()["total_paise"] == 0
    item_path = f"{path}/{contribution.json()['id']}"
    assert write(client, "PUT", item_path, {**payload, "amount": "201"}).status_code == 200
    assert client.get("/api/goals").json()[0]["completed"]
    with TestClient(client.app) as other:
        register(other, "goal-isolation@example.com")
        assert other.get("/api/goals").json() == []
        assert other.get(path).status_code == 404
        assert write(other, "DELETE", item_path).status_code == 404
        assert write(other, "DELETE", f"/api/goals/{goal['id']}").status_code == 404
    assert write(client, "DELETE", item_path).status_code == 204
    assert client.get("/api/goals").json()[0]["saved_paise"] == 5000
    assert write(client, "PUT", f"/api/goals/{goal['id']}", {**original, "completed": True}).json()["manually_completed"]
    assert write(client, "POST", "/api/goals", {**original, "target_date": "2020-01-01"}, key="expired-goal").json()["expired"]


@pytest.fixture
def recurring(client):
    register(client, "recurring@example.com")
    data = {"description": "Internet", "amount": "189.50", "kind": "expense", "category": "Bills and Utilities",
            "start_date": "2024-01-31", "end_date": "2024-03-31", "frequency": "monthly"}
    created = write(client, "POST", "/api/recurring", data)
    assert created.status_code == 201, created.text
    return f"/api/recurring/{created.json()['id']}"


def test_recurring_confirmation_controls_double_write(recurring, client):
    path = recurring
    assert write(client, "PATCH", path + "/status", {"active": False}).json()["status"] == "paused"
    due = {"due_date": "2024-01-31"}
    assert write(client, "POST", path + "/confirm", due).status_code == 409
    assert write(client, "PATCH", path + "/status", {"active": True}).json()["status"] == "overdue"
    with TestClient(client.app) as other:
        register(other, "recurring-isolation@example.com")
        assert other.get("/api/recurring").json() == []
        assert write(other, "POST", path + "/confirm", due).status_code == 404
    first = write(client, "POST", path + "/confirm", due)
    assert first.status_code == 200, first.text
    assert write(client, "POST", path + "/confirm", due).json() == first.json()
    assert client.get("/api/recurring").json()[0]["next_due_date"] == "2024-02-29"
    assert write(client, "POST", path + "/confirm", {"due_date": "2024-03-31"}).status_code == 409
    assert client.get("/api/transactions").json()["total"] == 1
    assert write(client, "DELETE", path).status_code == 204
    assert client.get("/api/transactions").json()["total"] == 1


@pytest.mark.skipif(not os.environ.get("PFA_TEST_POSTGRES_URL"), reason="Concurrent writers require isolated PostgreSQL connections")
def test_concurrent_recurring_confirmations_return_one_occurrence(recurring, client):
    from tests.conftest import csrf
    headers = {"X-CSRF-Token": csrf(client)}
    with ThreadPoolExecutor(max_workers=2) as pool:
        def confirm(_):
            return client.post(recurring + "/confirm", headers=headers, json={"due_date": "2024-01-31"})
        first, second = list(pool.map(confirm, range(2)))
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()
    assert client.get("/api/transactions").json()["total"] == 1
