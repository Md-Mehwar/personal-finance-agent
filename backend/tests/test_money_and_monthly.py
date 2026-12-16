from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.core.security import SESSION_LIFETIME, hash_password, session_expiration, utc_now, verify_password
from app.services.monthly import parse_month
from app.services.money import format_rupees, rupees_to_paise


def test_rupees_to_paise_uses_exact_integer_math() -> None:
    assert rupees_to_paise(Decimal("125.50")) == 12550
    assert rupees_to_paise("0.01") == 1
    assert format_rupees(12550) == "₹125.50"
    assert format_rupees(123456789) == "₹12,34,567.89"


@pytest.mark.parametrize("amount", ["0", "-1.00", "1.001", "NaN"])
def test_rupees_to_paise_rejects_invalid_amounts(amount: str) -> None:
    with pytest.raises(ValueError):
        rupees_to_paise(amount)


def test_calendar_boundaries_include_leap_day_and_year_rollover() -> None:
    assert parse_month("2024-02") == (date(2024, 2, 1), date(2024, 2, 29))
    assert parse_month("2025-02") == (date(2025, 2, 1), date(2025, 2, 28))
    assert parse_month("2026-12") == (date(2026, 12, 1), date(2026, 12, 31))
    with pytest.raises(ValueError):
        parse_month("0000-12")
    with pytest.raises(ValueError):
        parse_month("2024-2")


def test_password_hash_is_argon2id_and_verifies() -> None:
    password_hash = hash_password("a strong password")
    assert password_hash.startswith("$argon2id$")
    assert verify_password("a strong password", password_hash)
    assert not verify_password("a different password", password_hash)


def test_session_expiration_is_seven_days() -> None:
    created = utc_now()
    assert session_expiration(created) - created == SESSION_LIFETIME == timedelta(days=7)
