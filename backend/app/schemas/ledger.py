import re
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from app.schemas.common import Category
from app.services.monthly import parse_month


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Read(BaseModel):
    model_config = ConfigDict(from_attributes=True)


def clean_text(value: str) -> str:
    if "\x00" in value:
        raise ValueError("Text contains an invalid character")
    return value


def strict_date(value: object) -> object:
    if type(value) is date:
        return value
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("Date must use YYYY-MM-DD")
    return value


def cents_precision(value: Decimal) -> Decimal:
    if value.as_tuple().exponent < -2:
        raise ValueError("Use at most two decimal places")
    return value


def valid_month(value: str) -> str:
    parse_month(value)
    return value


Description = Annotated[str, Field(min_length=1, max_length=240), AfterValidator(clean_text)]
Notes = Annotated[str, Field(max_length=1000), AfterValidator(clean_text)]
Day = Annotated[date, BeforeValidator(strict_date)]
Month = Annotated[str, AfterValidator(valid_month)]
Money = Annotated[Decimal, Field(gt=0, le=1_000_000_000), AfterValidator(cents_precision)]
MoneyOrZero = Annotated[Decimal, Field(ge=0, le=1_000_000_000), AfterValidator(cents_precision)]
Kind = Literal["income", "expense"]


class IncomeCategory(StrEnum):
    SALARY = "Salary"
    FREELANCE = "Freelance"
    BUSINESS = "Business"
    SCHOLARSHIP = "Scholarship"
    INVESTMENT = "Investment Income"
    GIFTS = "Gifts"
    OTHER = "Other"


class IncomeInput(Input):
    description: Description
    amount: Money
    income_date: Day
    category: IncomeCategory
    notes: Notes | None = None


class IncomeRead(Read):
    id: str
    description: str
    amount_paise: int
    income_date: date
    category: str
    notes: str | None
    created_at: datetime
    updated_at: datetime


class LedgerFilters(Input):
    kind: Kind | None = None
    search: Annotated[str, Field(max_length=240), AfterValidator(clean_text)] = ""
    category: Category | IncomeCategory | None = None
    start: Day | None = None
    end: Day | None = None
    minimum: MoneyOrZero | None = None
    maximum: MoneyOrZero | None = None
    sort: Literal["newest", "oldest", "highest", "lowest"] = "newest"

    @model_validator(mode="after")
    def check_ranges(self) -> Self:
        if self.start is not None and self.end is not None and self.start > self.end:
            raise ValueError("Start date must be on or before end date")
        if self.minimum is not None and self.maximum is not None and self.minimum > self.maximum:
            raise ValueError("Minimum amount must be at most the maximum")
        return self


class LedgerQuery(LedgerFilters):
    page: int = Field(default=1, ge=1, le=100_000)
    page_size: int = Field(default=20, ge=1, le=100)


class Transaction(Read):
    id: str
    kind: Kind
    description: str
    amount_paise: int
    date: date
    category: str
    notes: str | None


class LedgerPage(Read):
    items: list[Transaction]
    total: int
    page: int
    page_size: int


class BudgetInput(Input):
    month: Month
    category: Literal["Overall"] | Category
    amount: Money


class BudgetRead(Read):
    id: str
    month: str
    category: str
    amount_paise: int
    spent_paise: int
    remaining_paise: int
    exceeded_paise: int
    used_percent: float
    status: Literal["normal", "approaching", "reached", "exceeded"]
