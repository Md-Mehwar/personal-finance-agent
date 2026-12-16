from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.schemas.analytics import Comparison, DailyTotal, MonthlyTotal, PeriodQuery, Summary, Totals
from app.services.ledger import percentage, transaction_rows
from app.services.monthly import parse_month
from app.services.money import format_rupees


def period_bounds(query: PeriodQuery, reference: date) -> tuple[date, date]:
    if query.period == "year":
        year = query.year or reference.year
        return date(year, 1, 1), date(year, 12, 31)
    if query.period == "custom":
        return query.start, query.end
    return parse_month(query.month or reference.isoformat()[:7])


def month_offset(month: str, offset: int) -> str | None:
    start, _ = parse_month(month)
    year, index = divmod(start.year * 12 + start.month - 1 + offset, 12)
    return f"{year:04d}-{index + 1:02d}" if 1 <= year <= 9999 else None


def totals(income: int, expenses: int, count: int) -> Totals:
    savings = income - expenses
    return Totals(income_paise=income, expense_paise=expenses, net_savings_paise=savings,
                  savings_rate=percentage(savings, income), transaction_count=count)


def grouped_transactions(db: Session, user_id: str, start: date, end: date):
    tx = transaction_rows(user_id, start, end)
    stmt = select(tx.c.date, tx.c.kind, tx.c.category, func.sum(tx.c.amount_paise), func.count()).group_by(
        tx.c.date, tx.c.kind, tx.c.category,
    )
    return db.execute(stmt).all()


def summarize(db: Session, user_id: str, start: date, end: date) -> Summary:
    categories: dict[str, int] = defaultdict(int)
    days: dict[date, list[int]] = defaultdict(lambda: [0, 0])
    income = expenses = count = 0
    for day, kind, category, value, quantity in grouped_transactions(db, user_id, start, end):
        amount = int(value)
        count += quantity
        if kind == "income":
            income += amount
            days[day][0] += amount
        else:
            expenses += amount
            days[day][1] += amount
            categories[category] += amount
    span = (end - start).days + 1
    sequence = [start + timedelta(days=index) for index in range(span)] if span <= 366 else sorted(days)
    daily = [DailyTotal(date=day, income_paise=days[day][0], expense_paise=days[day][1]) for day in sequence]
    top = max(daily, key=lambda day: day.expense_paise, default=None)
    return Summary(
        **totals(income, expenses, count).model_dump(), start=start, end=end,
        category_totals=dict(sorted(categories.items(), key=lambda row: (-row[1], row[0]))),
        daily=daily, highest_spending_day=top if top and top.expense_paise else None,
        average_daily_paise=int((Decimal(expenses) / Decimal(span)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
    )


def monthly_trend(db: Session, user_id: str, end_month: str, length: int = 12) -> list[MonthlyTotal]:
    months = [value for offset in range(1 - length, 1) if (value := month_offset(end_month, offset))]
    start = parse_month(months[0])[0]
    end = parse_month(months[-1])[1]
    sums = {value: [0, 0, 0] for value in months}
    for day, kind, _category, amount, count in grouped_transactions(db, user_id, start, end):
        row = sums[day.isoformat()[:7]]
        row[0 if kind == "income" else 1] += int(amount)
        row[2] += count
    return [MonthlyTotal(month=month, **totals(*sums[month]).model_dump()) for month in months]


def compare_months(db: Session, user_id: str, month: str, reference: date, existing: Summary | None = None):
    start, end = parse_month(month)
    prior_month = month_offset(month, -1)
    matched = start <= reference < end
    current = (existing if existing and not matched else summarize(db, user_id, start, reference if matched else end))
    previous = None
    previous_categories = {}
    if prior_month:
        prior_start, prior_end = parse_month(prior_month)
        if matched:
            prior_end = prior_start.replace(day=min(reference.day, prior_end.day))
        historical = summarize(db, user_id, prior_start, prior_end)
        if historical.transaction_count:
            previous = historical
            previous_categories = historical.category_totals
    comparison = Comparison(
        current_month=month, previous_month=prior_month, matched_days=matched, current=current, previous=previous,
        current_categories=current.category_totals, previous_categories=previous_categories,
        expense_change_percent=percentage(current.expense_paise - previous.expense_paise, previous.expense_paise) if previous else None,
        income_change_percent=percentage(current.income_paise - previous.income_paise, previous.income_paise) if previous else None,
    )
    return comparison


def insights(summary: Summary, comparison: Comparison, budget_usage: float | None) -> list[str]:
    messages = []
    if summary.category_totals:
        category, amount = next(iter(summary.category_totals.items()))
        messages.append(f"{category} was your largest spending category at {format_rupees(amount)} in this period.")
    if summary.expense_paise > summary.income_paise:
        messages.append(f"Expenses exceeded recorded income by {format_rupees(-summary.net_savings_paise)} in this period.")
    if comparison.expense_change_percent is not None and comparison.expense_change_percent != 0:
        direction = "up" if comparison.expense_change_percent > 0 else "down"
        messages.append(f"Recorded expenses were {direction} {abs(comparison.expense_change_percent):g}% in the monthly comparison.")
    if comparison.previous and comparison.current.net_savings_paise > comparison.previous.net_savings_paise:
        messages.append("Net savings increased in the monthly comparison.")
    food = "Food and Dining"
    previous_food = comparison.previous_categories.get(food, 0)
    food_change = percentage(comparison.current_categories.get(food, 0) - previous_food, previous_food)
    if food_change is not None and food_change != 0:
        direction = "increased" if food_change > 0 else "decreased"
        messages.append(f"Food and Dining spending {direction} by {abs(food_change):g}% in the monthly comparison.")
    if budget_usage is not None:
        messages.append(f"You used {budget_usage:g}% of the selected month's overall budget.")
    return messages
