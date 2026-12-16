import csv
import io
from datetime import timedelta

from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.api.finance_deps import today
from app.core.config import get_settings
from tests.conftest import add_expense, csrf, register
from tests.test_v2_ledger import write

CSV = b"description,type,category,amount,date\nDemo wage,income,Salary,500.05,2024-12-01\nBread,expense,Groceries,45.10,2024-12-10\n"


def upload(client, path, payload=CSV, content_type="text/csv"):
    return client.post(f"/api/transactions/import/{path}", content=payload,
                       headers={"Content-Type": content_type, "X-CSRF-Token": csrf(client)})


def test_csv_preview_commit_repeat_and_isolation(client):
    register(client, "csv@example.com")
    preview = upload(client, "preview")
    assert preview.status_code == 200, preview.text
    details = preview.json()
    assert details["ready_count"] == 2 and details["duplicate_count"] == 0
    assert client.get("/api/transactions").json()["total"] == 0
    url = f"{details['batch_id']}/confirm"
    assert upload(client, url, CSV.replace(b"500.05", b"600.00")).status_code == 409
    with TestClient(client.app) as other:
        register(other, "csv-other@example.com")
        assert upload(other, url).status_code == 404
        assert len(list(csv.reader(io.StringIO(other.get("/api/transactions/export").text)))) == 1
    result = upload(client, url)
    assert result.status_code == 200, result.text
    assert result.json() == {"imported": 2, "skipped": 0}
    assert upload(client, url).json() == result.json()
    assert upload(client, "preview").json()["duplicate_count"] == 2
    assert client.get("/api/stats/monthly?month=2024-12").json()["total_paise"] == 4510
    assert client.get("/api/transactions/export?month=2024-12&kind=expense").text.count("Bread") == 1
    assert "Demo wage" not in client.get("/api/transactions/export?month=2024-12&kind=expense").text
    assert "Bread" not in client.get("/api/transactions/export?month=2024-11").text


def test_invalid_csv_is_atomic_and_exports_escape_formulas(client, monkeypatch):
    register(client, "csv-validator@example.com")
    malformed = upload(client, "preview", b"name,bad\nMystery,40\n")
    assert malformed.status_code == 422
    invalid = upload(client, "preview", CSV + b"Wrong,expense,Salary,4.001,2024-12-01\n")
    assert invalid.json()["invalid_count"] == 1 and invalid.json()["batch_id"] is None
    assert upload(client, "preview", b'not even a "valid CSV').status_code == 422
    assert upload(client, "preview", content_type="application/json").status_code == 415
    assert client.get("/api/transactions").json()["total"] == 0
    assert client.get("/api/transactions/import/template").text.startswith("\ufeffdescription,type,category,amount,date")
    assert len(list(csv.reader(io.StringIO(client.get("/api/transactions/import/template").text)))) == 3
    add_expense(client, description="=10+1")
    assert "'=10+1" in client.get("/api/transactions/export").text
    monkeypatch.setenv("CSV_MAX_BYTES", "1024")
    monkeypatch.setenv("CSV_MAX_ROWS", "2")
    get_settings.cache_clear()
    assert upload(client, "preview", b"x" * 1025).status_code == 413
    assert upload(client, "preview", CSV + b"Coins,expense,Other,1,2024-12-11\n").status_code == 413
    assert client.post("/api/settings/password", content=b"x" * 65537).status_code == 413


def test_pdf_uses_shared_totals_and_embeds_inr(client):
    assert client.get("/api/reports/pdf?month=2024-12").status_code == 401
    register(client, "statement@example.com")
    add_expense(client, description="Own synthetic expense", amount="72.50")
    write(client, "POST", "/api/income", {"description": "Payroll", "income_date": "2024-12-01", "amount": "1300", "category": "Salary"})
    with TestClient(client.app) as other:
        register(other, "statement-other@example.com")
        add_expense(other, description="Other confidential fixture", amount="888.88")
    reply = client.get("/api/reports/pdf?period=month&month=2024-12")
    assert reply.status_code == 200 and reply.content.startswith(b"%PDF-")
    assert reply.headers["content-disposition"].endswith('2024-12-31.pdf"')
    pdf = PdfReader(io.BytesIO(reply.content))
    text = " ".join(page.extract_text() for page in pdf.pages)
    assert "₹1,300.00" in text and "₹72.50" in text and "₹1,227.50" in text
    assert "Own synthetic expense" in text and "Other confidential fixture" not in text
    assert client.get("/api/reports/pdf?period=custom&start=2024-12-01&end=2024-12-10").status_code == 200
    assert client.get("/api/reports/pdf?period=year&year=2024").status_code == 200


def test_notifications_deduplicate_and_read_state_is_private(client):
    register(client, "alerts@example.com")
    reference = today()
    month = reference.isoformat()[:7]
    date = reference.isoformat()
    budget = {"month": month, "category": "Overall", "amount": "100"}
    assert write(client, "POST", "/api/budgets", budget).status_code == 201
    expense = add_expense(client, date=date, amount="80")
    assert client.get("/api/notifications").json()["unread"] == 1
    assert client.get("/api/notifications").json()["unread"] == 1
    for amount in ("100", "101"):
        assert write(client, "PUT", f"/api/expenses/{expense['id']}", {
            "description": "Updated lunch", "category": "Food and Dining", "amount": amount, "expense_date": date,
        }).status_code == 200
        client.get("/api/notifications").raise_for_status()
    goal = {"name": "Emergency fixture", "target": "100", "initial": "100", "target_date": date}
    assert write(client, "POST", "/api/goals", goal).status_code == 201
    assert write(client, "POST", "/api/goals", {**goal, "name": "Near target", "initial": "0"}, key="near-goal-fixture").status_code == 201
    upcoming = {"description": "Subscription", "kind": "expense", "amount": "11", "category": "Entertainment",
                "start_date": (reference + timedelta(days=2)).isoformat(), "frequency": "monthly"}
    assert write(client, "POST", "/api/recurring", upcoming).status_code == 201
    assert write(client, "POST", "/api/recurring", {**upcoming, "start_date": (reference - timedelta(days=1)).isoformat()}, key="overdue-fixture").status_code == 201
    notifications = client.get("/api/notifications").json()
    assert notifications["unread"] == 7
    record_id = notifications["items"][0]["id"]
    with TestClient(client.app) as other:
        register(other, "alerts-other@example.com")
        assert other.get("/api/notifications").json() == {"items": [], "unread": 0}
        assert write(other, "POST", f"/api/notifications/{record_id}/read").status_code == 404
    assert write(client, "POST", f"/api/notifications/{record_id}/read").status_code == 204
    assert client.get("/api/notifications").json()["unread"] == 6
    assert write(client, "POST", "/api/notifications/read-all").status_code == 204
    assert client.get("/api/notifications").json()["unread"] == 0


def test_settings_password_change_revokes_other_sessions(client):
    email = "profile@example.com"
    register(client, email)
    assert write(client, "PATCH", "/api/settings/profile", {"name": "Updated Demo"}).json()["name"] == "Updated Demo"
    prefs = {"dashboard_period": "previous", "goal_notifications": False}
    assert write(client, "PUT", "/api/settings/preferences", prefs).status_code == 200
    data = client.get("/api/settings").json()
    assert data["profile"]["email"] == email and data["profile"]["name"] == "Updated Demo"
    assert data["preferences"]["dashboard_period"] == "previous" and not data["preferences"]["goal_notifications"]
    with TestClient(client.app) as second:
        assert write(second, "POST", "/api/auth/login", {"email": email, "password": "long-test-password"}).status_code == 200
        assert write(client, "POST", "/api/settings/password", {"current_password": "wrong-pass", "new_password": "new-example-password"}).status_code == 403
        assert second.get("/api/auth/me").status_code == 200
        assert write(client, "POST", "/api/settings/password", {"current_password": "long-test-password", "new_password": "new-example-password"}).status_code == 204
        assert client.get("/api/auth/me").status_code == 200
        assert second.get("/api/auth/me").status_code == 401
        assert write(second, "POST", "/api/auth/login", {"email": email, "password": "long-test-password"}).status_code == 401
        assert write(second, "POST", "/api/auth/login", {"email": email, "password": "new-example-password"}).status_code == 200


def test_private_routes_and_csv_contract(client):
    for path in ("/api/transactions", "/api/overview", "/api/analytics", "/api/settings", "/api/notifications"):
        assert client.get(path).status_code == 401
    register(client, "request-boundaries@example.com")
    assert client.put("/api/settings/preferences", json={"dashboard_period": "previous"}).status_code == 403
    assert client.get("/api/transactions", params={"user_id": "someone-else"}).status_code == 422
    recorded = add_expense(client, description="100% paper & supplies")
    add_expense(client, description="Other supplies", key="price-filter-key")
    found = client.get("/api/transactions", params={"search": "%"}).json()["items"]
    assert [item["id"] for item in found] == [recorded["id"]]
    openapi = client.get("/openapi.json").json()
    assert "text/csv" in openapi["paths"]["/api/transactions/export"]["get"]["responses"]["200"]["content"]
    assert "text/csv" in openapi["paths"]["/api/transactions/import/preview"]["post"]["requestBody"]["content"]
