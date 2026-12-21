from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.finance_deps import Account, Store, today
from app.models.planning import RecurringSchedule
from app.schemas.analytics import Analytics, Overview, PeriodQuery
from app.schemas.ledger import LedgerFilters, Month
from app.services.analytics import compare_months, insights, monthly_trend, period_bounds, summarize
from app.services.financial_insights import dashboard_insights
from app.services.ledger import filtered_transactions, month_budgets
from app.services.monthly import parse_month
from app.services.planning import goals_for, schedule_view

router = APIRouter(tags=["financial analytics"])


@router.get("/insights")
def account_insights(user: Account, db: Store, month: Month | None = None):
    reference = today()
    return dashboard_insights(db, user.id, month or reference.isoformat()[:7], reference)


@router.get("/overview", response_model=Overview)
def overview(user: Account, db: Store, month: Month | None = None):
    reference = today()
    selected = month or reference.isoformat()[:7]
    start, end = parse_month(selected)
    summary = summarize(db, user.id, start, end)
    recent = db.execute(filtered_transactions(user.id, LedgerFilters()).limit(8)).mappings()
    largest = db.execute(filtered_transactions(user.id, LedgerFilters(kind="expense", start=start, end=end, sort="highest")).limit(5)).mappings()
    schedules = db.scalars(
        select(RecurringSchedule).where(RecurringSchedule.user_id == user.id, RecurringSchedule.active.is_(True),
                                      RecurringSchedule.next_due_date <= reference + timedelta(days=7))
        .order_by(RecurringSchedule.next_due_date, RecurringSchedule.id).limit(8)
    ).all()
    return Overview(
        month=selected, summary=summary, comparison=compare_months(db, user.id, selected, reference, summary),
        trend=monthly_trend(db, user.id, selected, 6),
        budgets=month_budgets(db, user.id, selected, spending=summary.category_totals, total=summary.expense_paise),
        recent=list(recent), largest_expenses=list(largest), upcoming=[schedule_view(schedule, reference) for schedule in schedules],
        goals=goals_for(db, user.id, reference)[:6],
    )


@router.get("/analytics", response_model=Analytics)
def analytics(period: Annotated[PeriodQuery, Query()], user: Account, db: Store):
    reference = today()
    start, end = period_bounds(period, reference)
    summary = summarize(db, user.id, start, end)
    month = end.isoformat()[:7]
    comparison = compare_months(db, user.id, month, reference)
    largest = db.execute(filtered_transactions(user.id, LedgerFilters(start=start, end=end, sort="highest")).limit(10)).mappings()
    budgets = month_budgets(db, user.id, month) if period.period == "month" else []
    budget_usage = next((item.used_percent for item in budgets if item.category == "Overall"), None)
    return Analytics(summary=summary, comparison=comparison, trend=monthly_trend(db, user.id, month),
                     largest_transactions=list(largest), insights=insights(summary, comparison, budget_usage))
