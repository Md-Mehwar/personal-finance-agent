from fastapi.testclient import TestClient

from app.core.config import Settings
from app.schemas.common import CATEGORIES
from tests.conftest import add_expense, ask, csrf, register


def test_monthly_totals_reconcile_and_empty_month_is_zero(client) -> None:
    register(client, "monthly@example.com")
    add_expense(client, amount="125.50", date="2024-11-30", description="Lunch", category="Food and Dining", key="monthly-key-001")
    add_expense(client, amount="50.20", date="2024-11-01", description="Bus pass", category="Transportation", key="monthly-key-002")
    add_expense(client, amount="3.00", date="2024-12-01", description="Coffee", category="Food and Dining", key="monthly-key-003")

    november = client.get("/api/stats/monthly?month=2024-11").json()
    assert november["total_paise"] == 17570
    assert november["expense_count"] == 2
    assert november["category_totals"] == {"Food and Dining": 12550, "Transportation": 5020}
    assert sum(november["category_totals"].values()) == november["total_paise"]
    empty = client.get("/api/stats/monthly?month=2025-02").json()
    assert empty == {"month": "2025-02", "total_paise": 0, "expense_count": 0, "category_totals": {}}
    assert client.get("/api/stats/monthly?month=2024-13").status_code == 422
    assert client.get("/api/stats/monthly?month=0000-12").status_code == 422


def test_ai_category_suggestions_and_invalid_output(client, monkeypatch) -> None:
    register(client, "suggest@example.com")
    examples = {
        "Lunch at restaurant": "Food and Dining",
        "Uber ride to college": "Transportation",
        "Netflix subscription": "Entertainment",
        "Purchased Python course": "Education",
        "Electricity bill": "Bills and Utilities",
    }
    for description, category in examples.items():
        response = client.post(
            "/api/expenses/suggest-category",
            headers={"X-CSRF-Token": csrf(client)},
            json={"description": description},
        )
        assert response.status_code == 200
        assert response.json()["category"] == category
    assert len(CATEGORIES) == 10

    import app.api.expenses as expense_routes

    monkeypatch.setattr(expense_routes, "suggest_category", lambda *_args: "Unsupported")
    response = client.post(
        "/api/expenses/suggest-category",
        headers={"X-CSRF-Token": csrf(client)},
        json={"description": "A test expense"},
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "ai_invalid_response"


def test_missing_live_ai_configuration_is_non_blocking(client, monkeypatch) -> None:
    register(client, "no-ai@example.com")
    import app.api.expenses as expense_routes

    monkeypatch.setattr(expense_routes, "get_settings", lambda: Settings(ai_provider="openai", openai_api_key=None))
    response = client.post(
        "/api/expenses/suggest-category",
        headers={"X-CSRF-Token": csrf(client)},
        json={"description": "Coffee"},
    )
    assert response.status_code == 503
    assert client.get("/api/expenses").status_code == 200
    add_expense(client, category="Shopping")
    assert client.get("/api/expenses").json()["items"][0]["category"] == "Shopping"


def test_spending_assistant_uses_verified_monthly_totals(client) -> None:
    register(client, "assistant@example.com")
    add_expense(client, amount="125.50", date="2024-11-14", description="Restaurant lunch", category="Food and Dining", key="assistant-key-001")
    add_expense(client, amount="40.25", date="2024-11-15", description="Metro ride", category="Transportation", key="assistant-key-002")
    dashboard = client.get("/api/stats/monthly?month=2024-11").json()

    total = ask(client, "How much did I spend in November 2024?")
    assert total.status_code == 200
    assert total.json()["month"] == "2024-11"
    assert "₹165.75" in total.json()["answer"]
    assert "November 2024" in total.json()["answer"]
    assert dashboard["total_paise"] == 16575
    assert "₹165.75" in total.json()["answer"]

    category = ask(client, "How much did I spend on food in November 2024?")
    assert "₹125.50" in category.json()["answer"]
    top = ask(client, "Which category did I spend the most on in November 2024?")
    assert "Food and Dining" in top.json()["answer"]
    count = ask(client, "How many expenses did I record in November 2024?")
    assert "2 expenses" in count.json()["answer"]


def test_spending_assistant_clarification_supports_follow_up(client) -> None:
    register(client, "clarify@example.com")
    add_expense(client, amount="8.00", date="2024-11-01", description="Coffee", category="Food and Dining", key="clarify-key-001")
    unclear = ask(client, "How much did I spend last year?")
    assert unclear.status_code == 200
    assert unclear.json()["clarification_needed"] is True
    assert unclear.json()["month"] is None

    follow_up = ask(client, "November 2024", context="How much did I spend last year?")
    assert follow_up.status_code == 200
    assert follow_up.json()["month"] == "2024-11"
    assert "₹8.00" in follow_up.json()["answer"]


def test_account_isolation_covers_expenses_stats_and_chat(client) -> None:
    register(client, "first@example.com", "First User")
    second = TestClient(client.app)
    try:
        register(second, "second@example.com", "Second User")
        add_expense(client, amount="999.99", date="2024-11-05", description="Private lunch", key="isolate-key-001")

        assert len(client.get("/api/expenses").json()["items"]) == 1
        assert second.get("/api/expenses").json()["items"] == []
        assert client.get("/api/stats/monthly?month=2024-11").json()["total_paise"] == 99999
        assert second.get("/api/stats/monthly?month=2024-11").json()["total_paise"] == 0
        answer = ask(second, "How much did I spend in November 2024?")
        assert answer.status_code == 200
        assert "₹0.00" in answer.json()["answer"]
        add_expense(second, amount="12.34", date="2024-11-05", description="Transit pass", category="Transportation", key="isolate-key-001")
        assert client.get("/api/stats/monthly?month=2024-11").json()["category_totals"] == {"Food and Dining": 99999}
        assert second.get("/api/stats/monthly?month=2024-11").json()["category_totals"] == {"Transportation": 1234}
        assert [row["description"] for row in second.get("/api/expenses").json()["items"]] == ["Transit pass"]
        assert "₹12.34" in ask(second, "How much did I spend in November 2024?").json()["answer"]
        assert "₹999.99" in ask(client, "How much did I spend in November 2024?").json()["answer"]
        tamper = ask(second, "How much did I spend in November 2024?", user_id="first-user")
        assert tamper.status_code == 422
    finally:
        second.close()


def test_health_and_consistent_error_envelopes(client) -> None:
    health = client.get("/api/health")
    assert health.json() == {"status": "ok"}
    assert health.headers["cache-control"] == "no-store"
    assert "error" in client.get("/api/unknown").json()
    invalid = client.post("/api/auth/register", json={"name": "Bad", "email": "not-an-email", "password": "short"})
    assert invalid.status_code == 403
    invalid = client.post(
        "/api/auth/register",
        headers={"X-CSRF-Token": csrf(client)},
        json={"name": "Bad", "email": "not-an-email", "password": "short"},
    )
    assert invalid.status_code == 422
    assert "error" in invalid.json()
