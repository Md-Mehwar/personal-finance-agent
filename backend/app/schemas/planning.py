from datetime import date
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, Field, model_validator

from app.schemas.common import Category
from app.schemas.ledger import Day, Description, IncomeCategory, Input, Kind, Money, MoneyOrZero, Notes, Read, clean_text


class GoalInput(Input):
    name: Annotated[str, Field(min_length=1, max_length=120), AfterValidator(clean_text)]
    target_date: Day
    target: Money
    initial: MoneyOrZero = 0
    description: Notes | None = None
    completed: bool = False


class GoalRead(Read):
    id: str
    name: str
    target_date: date
    description: str | None
    target_paise: int
    initial_paise: int
    saved_paise: int
    remaining_paise: int
    progress_percent: float
    days_remaining: int
    suggested_monthly_paise: int | None
    completed: bool
    manually_completed: bool
    expired: bool


class ContributionInput(Input):
    date: Day
    amount: Money
    notes: Notes | None = None


class ContributionRead(Read):
    id: str
    amount_paise: int
    date: date
    notes: str | None


Frequency = Literal["weekly", "monthly", "quarterly", "yearly"]


class ScheduleInput(Input):
    description: Description
    kind: Kind
    amount: Money
    category: Category | IncomeCategory
    frequency: Frequency
    start_date: Day
    end_date: Day | None = None
    active: bool = True

    @model_validator(mode="after")
    def validate_schedule(self) -> Self:
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("End date must be on or after start date")
        choices = IncomeCategory if self.kind == "income" else Category
        if str(self.category) not in {item.value for item in choices}:
            raise ValueError("Select a category for this transaction type")
        return self


class ScheduleRead(Read):
    id: str
    description: str
    kind: Kind
    amount_paise: int
    category: str
    frequency: Frequency
    start_date: date
    end_date: date | None
    next_due_date: date | None
    active: bool
    status: Literal["paused", "overdue", "due", "upcoming", "ended"]


class SetActive(Input):
    active: bool


class ConfirmOccurrence(Input):
    due_date: Day


class OccurrenceRead(Read):
    id: str
    due_date: date
    kind: Kind
    transaction_id: str
