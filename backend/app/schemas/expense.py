import re
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import Category


class ExpenseCreate(BaseModel):
    description: str = Field(min_length=1, max_length=240)
    amount: Decimal
    expense_date: date
    category: Category

    model_config = ConfigDict(extra="forbid")

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str) -> str:
        value = " ".join(value.split())
        if not value or "\x00" in value:
            raise ValueError("Description is required")
        return value

    @field_validator("expense_date", mode="before")
    @classmethod
    def validate_expense_date(cls, value: object) -> object:
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError("Expense date must use YYYY-MM-DD")
        return value

    @field_validator("amount")
    @classmethod
    def validate_amount(cls, value: Decimal) -> Decimal:
        if not value.is_finite() or value <= 0:
            raise ValueError("Amount must be greater than zero")
        if value.as_tuple().exponent < -2:
            raise ValueError("Amount cannot have more than two decimal places")
        if value > Decimal("1000000000"):
            raise ValueError("Amount is too large")
        return value


class ExpenseRead(BaseModel):
    id: str
    description: str
    amount_paise: int
    expense_date: date
    category: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ExpenseList(BaseModel):
    items: list[ExpenseRead]
