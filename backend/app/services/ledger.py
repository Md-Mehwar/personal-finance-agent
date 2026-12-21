from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import String, cast, func, literal, select, union_all
from sqlalchemy.orm import Session

from app.models.expense import Expense
from app.models.ledger import Budget, Income
from app.schemas.ledger import BudgetRead, LedgerFilters, LedgerPage, LedgerQuery
from app.services.monthly import get_monthly_spending


def percentage(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return float((Decimal(numerator) * 100 / Decimal(denominator)).quantize(Decimal(".01"), rounding=ROUND_HALF_UP))


def transaction_rows(user_id: str, start: date | None = None, end: date | None = None):
    rows = []
    for model, kind, day, notes in (
        (Expense, "expense", Expense.expense_date, cast(literal(None), String)),
        (Income, "income", Income.income_date, Income.notes),
    ):
        query = select(
            model.id, literal(kind).label("kind"), model.description, model.amount_paise,
            day.label("date"), model.category, notes.label("notes"), model.created_at,
        ).where(model.user_id == user_id)
        if start is not None:
            query = query.where(day >= start)
        if end is not None:
            query = query.where(day <= end)
        rows.append(query)
    return union_all(*rows).subquery()


def filtered_transactions(user_id: str, filters: LedgerFilters):
    rows = transaction_rows(user_id, filters.start, filters.end)
    query = select(rows)
    if filters.kind:
        query = query.where(rows.c.kind == filters.kind)
    if filters.search:
        query = query.where(func.lower(rows.c.description).contains(filters.search.lower(), autoescape=True))
    if filters.category:
        query = query.where(rows.c.category == str(filters.category))
    if filters.minimum is not None:
        query = query.where(rows.c.amount_paise >= int(filters.minimum * 100))
    if filters.maximum is not None:
        query = query.where(rows.c.amount_paise <= int(filters.maximum * 100))
    order = {
        "newest": (rows.c.date.desc(), rows.c.created_at.desc()),
        "oldest": (rows.c.date.asc(), rows.c.created_at.asc()),
        "highest": (rows.c.amount_paise.desc(), rows.c.date.desc()),
        "lowest": (rows.c.amount_paise.asc(), rows.c.date.desc()),
    }
    return query.order_by(*order[filters.sort], rows.c.kind, rows.c.id)


def ledger_page(db: Session, user_id: str, filters: LedgerQuery) -> LedgerPage:
    query = filtered_transactions(user_id, filters)
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    records = db.execute(query.limit(filters.page_size).offset((filters.page - 1) * filters.page_size)).mappings()
    return LedgerPage(items=list(records), total=total or 0, page=filters.page, page_size=filters.page_size)


def budget_status(spent: int, allocated: int) -> str:
    if spent > allocated:
        return "exceeded"
    if spent == allocated:
        return "reached"
    return "approaching" if spent * 5 >= allocated * 4 else "normal"


def budget_view(budget: Budget, spending: dict[str, int], total: int) -> BudgetRead:
    used = total if budget.category == "Overall" else spending.get(budget.category, 0)
    capacity = budget.amount_paise
    return BudgetRead(
        id=budget.id, month=budget.month, category=budget.category, amount_paise=capacity,
        spent_paise=used, remaining_paise=max(0, capacity - used), exceeded_paise=max(0, used - capacity),
        used_percent=percentage(used, capacity), status=budget_status(used, capacity),
    )


def month_budgets(db: Session, user_id: str, month: str, *, spending=None, total=None, limit: int | None = None) -> list[BudgetRead]:
    statement = select(Budget).where(Budget.user_id == user_id, Budget.month == month).order_by(Budget.category)
    if limit is not None:
        statement = statement.limit(limit)
    rows = db.scalars(statement).all()
    if not rows:
        return []
    if spending is None or total is None:
        stats = get_monthly_spending(db, user_id, month)
        spending, total = stats.category_totals, stats.total_paise
    return [budget_view(row, spending, total) for row in rows]
