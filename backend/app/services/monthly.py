import re
from calendar import monthrange
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.expense import Expense
from app.schemas.common import CATEGORIES
from app.schemas.stats import MonthlyStats


def parse_month(value: str) -> tuple[date, date]:
    if not re.fullmatch(r"(?!0000)[0-9]{4}-(0[1-9]|1[0-2])", value):
        raise ValueError("Month must use YYYY-MM format")
    year, month = map(int, value.split("-"))
    start = date(year, month, 1)
    end = date(year, month, monthrange(year, month)[1])
    return start, end


def get_monthly_spending(db: Session, user_id: str, month: str) -> MonthlyStats:
    start, end = parse_month(month)
    filters = (Expense.user_id == user_id, Expense.expense_date >= start, Expense.expense_date <= end)
    # Read totals and counts in one snapshot, including during concurrent expense creation.
    rows = db.execute(
        select(Expense.category, func.sum(Expense.amount_paise), func.count(Expense.id))
        .where(*filters)
        .group_by(Expense.category)
    ).all()
    category_totals = {category: int(amount) for category, amount, _count in rows}
    return MonthlyStats(
        month=month,
        total_paise=sum(category_totals.values()),
        expense_count=sum(count for _category, _amount, count in rows),
        category_totals=ordered_category_totals(category_totals),
    )


def ordered_category_totals(totals: dict[str, int]) -> dict[str, int]:
    order = {category: index for index, category in enumerate(CATEGORIES)}
    return dict(sorted(totals.items(), key=lambda item: order.get(item[0], len(order))))
