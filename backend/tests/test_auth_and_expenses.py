from datetime import timedelta

from sqlalchemy import select

from app.core.database import get_db
from app.core.security import hash_token, utc_now
from app.models.session import AuthSession
from app.services.rate_limit import limiter
from tests.conftest import add_expense, csrf, register


def test_registration_duplicate_login_logout_and_bad_credentials(client) -> None:
    account = register(client, "Person@Example.com")
    assert account["email"] == "person@example.com"
    assert client.get("/api/auth/me").status_code == 200

    duplicate = client.post(
        "/api/auth/register",
        headers={"X-CSRF-Token": csrf(client)},
        json={"name": "Again", "email": "person@example.com", "password": "long-test-password"},
    )
    assert duplicate.status_code == 409

    limiter.clear()
    invalid = client.post(
        "/api/auth/login",
        headers={"X-CSRF-Token": csrf(client)},
        json={"email": "person@example.com", "password": "wrong-password"},
    )
    assert invalid.status_code == 401
    login = client.post(
        "/api/auth/login",
        headers={"X-CSRF-Token": csrf(client)},
        json={"email": "PERSON@example.com", "password": "long-test-password"},
    )
    assert login.status_code == 200
    assert login.json()["id"] == account["id"]
    logout = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf(client)})
    assert logout.status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_session_expiration_rejects_restoration(client) -> None:
    register(client, "expiry@example.com")
    raw_token = client.cookies.get("pfa_session")
    db_generator = client.app.dependency_overrides[get_db]()
    db = next(db_generator)
    try:
        row = db.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(raw_token)))
        row.expires_at = utc_now() - timedelta(seconds=1)
        db.commit()
    finally:
        db_generator.close()
    response = client.get("/api/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "session_expired"


def test_csrf_and_unauthenticated_requests_are_rejected(client) -> None:
    assert client.get("/api/expenses").status_code == 401
    token = csrf(client)
    bad = client.post("/api/auth/register", json={"name": "Test", "email": "x@example.com", "password": "long-test-password"})
    assert bad.status_code == 403
    register(client, "secure@example.com")
    no_csrf = client.post(
        "/api/expenses",
        headers={"Idempotency-Key": "expense-key-0001"},
        json={"description": "Coffee", "amount": "2.50", "expense_date": "2024-12-01", "category": "Food and Dining"},
    )
    assert no_csrf.status_code == 403
    assert token != ""


def test_expense_validation_persistence_and_idempotency(client) -> None:
    register(client, "spend@example.com")
    saved = add_expense(client)
    assert saved["amount_paise"] == 12550
    duplicate = client.post(
        "/api/expenses",
        headers={"X-CSRF-Token": csrf(client), "Idempotency-Key": "expense-key-0001"},
        json={"description": "Lunch at restaurant", "amount": "125.50", "expense_date": "2024-12-01", "category": "Food and Dining"},
    )
    assert duplicate.status_code == 201
    assert duplicate.json()["id"] == saved["id"]
    conflict = client.post(
        "/api/expenses",
        headers={"X-CSRF-Token": csrf(client), "Idempotency-Key": "expense-key-0001"},
        json={"description": "Coffee", "amount": "12.00", "expense_date": "2024-12-01", "category": "Food and Dining"},
    )
    assert conflict.status_code == 409
    for amount in ("0", "-1.00", "1.001"):
        response = client.post(
            "/api/expenses",
            headers={"X-CSRF-Token": csrf(client), "Idempotency-Key": f"expense-key-{amount.replace('.', ''):0>4}"},
            json={"description": "Invalid", "amount": amount, "expense_date": "2024-12-01", "category": "Food and Dining"},
        )
        assert response.status_code == 422
    unsupported = client.post(
        "/api/expenses",
        headers={"X-CSRF-Token": csrf(client), "Idempotency-Key": "expense-key-unsupported"},
        json={"description": "Invalid", "amount": "1", "expense_date": "2024-12-01", "category": "Crypto"},
    )
    assert unsupported.status_code == 422
    assert len(client.get("/api/expenses").json()["items"]) == 1


def test_expense_future_date_and_extra_payload_are_rejected(client) -> None:
    register(client, "invalid@example.com")
    future = client.post(
        "/api/expenses",
        headers={"X-CSRF-Token": csrf(client), "Idempotency-Key": "expense-key-future"},
        json={"description": "Future", "amount": "1.00", "expense_date": "9999-01-01", "category": "Other"},
    )
    assert future.status_code == 422
    extra = client.post(
        "/api/expenses",
        headers={"X-CSRF-Token": csrf(client), "Idempotency-Key": "expense-key-extra1"},
        json={"description": "Test", "amount": "1.00", "expense_date": "2024-12-01", "category": "Other", "user_id": "somebody-else"},
    )
    assert extra.status_code == 422
    assert "somebody-else" not in extra.text
    assert all("input" not in issue for issue in extra.json()["error"]["issues"])


def test_sign_in_rotates_csrf_and_revokes_previous_browser_session(client) -> None:
    register(client, "rotate@example.com")
    previous_session = client.cookies.get("pfa_session")
    previous_csrf = csrf(client)
    response = client.post(
        "/api/auth/login",
        headers={"X-CSRF-Token": previous_csrf},
        json={"email": "rotate@example.com", "password": "long-test-password"},
    )
    session_cookie = next(value for value in response.headers.get_list("set-cookie") if value.startswith("pfa_session="))
    assert "HttpOnly" in session_cookie and "SameSite=strict" in session_cookie and "Max-Age=604800" in session_cookie
    assert response.headers["X-CSRF-Token"] != previous_csrf
    assert client.post("/api/chat", json={"message": "Total spending?"}, headers={"X-CSRF-Token": previous_csrf}).status_code == 403
    assert client.post("/api/chat", json={"message": "Total spending?"}, headers={"X-CSRF-Token": csrf(client)}).status_code == 200
    client.cookies.clear()
    client.cookies.set("pfa_session", previous_session)
    assert client.get("/api/auth/me").status_code == 401


def test_invalid_calendar_dates_and_description_are_rejected(client) -> None:
    register(client, "validate@example.com")
    payload = {"description": "Test", "amount": "1.00", "expense_date": "2024-12-01", "category": "Other"}
    headers = {"X-CSRF-Token": csrf(client), "Idempotency-Key": "expense-invalid-format"}
    for date in ("2023-02-29", "2024-11-31", "2024-02-29T00:00:00", 1709251200):
        assert client.post("/api/expenses", headers=headers, json={**payload, "expense_date": date}).status_code == 422
    assert client.post("/api/expenses", headers=headers, json={**payload, "description": " "}).status_code == 422
    assert client.post("/api/expenses", headers=headers, json={**payload, "expense_date": "2024-02-29"}).status_code == 201
