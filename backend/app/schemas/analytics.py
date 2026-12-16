from datetime import date
from typing import Literal, Self

from pydantic import Field, model_validator

from app.schemas.ledger import BudgetRead, Day, Input, Month, Read, Transaction
from app.schemas.planning import GoalRead, ScheduleRead


class PeriodQuery(Input):
    period: Literal["month", "year", "custom"] = "month"
    month: Month | None = None
    year: int | None = Field(default=None, ge=1, le=9999)
    start: Day | None = None
    end: Day | None = None

    @model_validator(mode="after")
    def validate_period(self) -> Self:
        if self.period == "custom":
            if self.start is None or self.end is None or self.end < self.start:
                raise ValueError("Choose an ordered start and end date")
            if (self.end - self.start).days > 3660:
                raise ValueError("Choose a range of at most ten years")
        return self


class Totals(Read):
    income_paise: int
    expense_paise: int
    net_savings_paise: int
    savings_rate: float | None
    transaction_count: int


class DailyTotal(Read):
    date: date
    income_paise: int
    expense_paise: int


class MonthlyTotal(Totals):
    month: str


class Summary(Totals):
    start: date
    end: date
    category_totals: dict[str, int]
    daily: list[DailyTotal]
    highest_spending_day: DailyTotal | None
    average_daily_paise: int


class Comparison(Read):
    current_month: str
    previous_month: str | None
    matched_days: bool
    current: Totals
    previous: Totals | None
    current_categories: dict[str, int]
    previous_categories: dict[str, int]
    expense_change_percent: float | None
    income_change_percent: float | None


class Analytics(Read):
    summary: Summary
    comparison: Comparison
    trend: list[MonthlyTotal]
    largest_transactions: list[Transaction]
    insights: list[str]


class Overview(Read):
    month: str
    summary: Summary
    comparison: Comparison
    trend: list[MonthlyTotal]
    budgets: list[BudgetRead]
    recent: list[Transaction]
    largest_expenses: list[Transaction]
    upcoming: list[ScheduleRead]
    goals: list[GoalRead]
