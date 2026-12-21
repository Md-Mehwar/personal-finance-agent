from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from statistics import median

from sqlalchemy.orm import Session

from app.agent.schemas import Plan
from app.schemas.ledger import LedgerQuery
from app.services.analytics import month_offset, monthly_trend, summarize
from app.services.ledger import ledger_page, month_budgets, percentage
from app.services.money import rupees_to_paise
from app.services.monthly import parse_month

FLEXIBLE_CATEGORIES = {"Shopping", "Entertainment", "Food and Dining", "Travel", "Other"}


def round_paise(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def historical_basis(db: Session, user_id: str, reference: date, months: int) -> dict:
    last = month_offset(reference.isoformat()[:7], -1)
    if last is None:
        return {"months": [], "observed_months": 0}
    rows = monthly_trend(db, user_id, last, months)
    first, last_day = parse_month(rows[0].month)[0], parse_month(rows[-1].month)[1]
    categories = summarize(db, user_id, first, last_day).category_totals
    income = sum(row.income_paise for row in rows)
    expenses = sum(row.expense_paise for row in rows)
    def average(value: int) -> int:
        return round_paise(Decimal(value) / len(rows))
    return {
        "months": [row.month for row in rows],
        "observed_months": sum(bool(row.transaction_count) for row in rows),
        "average_income_paise": average(income),
        "average_expenses_paise": average(expenses),
        "average_savings_paise": average(income - expenses),
        "historical_savings_rate": percentage(income - expenses, income),
        "category_averages_paise": {name: average(value) for name, value in categories.items()},
    }


def forecast(db: Session, user_id: str, reference: date, months: int) -> dict:
    history = historical_basis(db, user_id, reference, months)
    month = reference.isoformat()[:7]
    start, end = parse_month(month)
    current = summarize(db, user_id, start, reference)
    enough_days = reference.day >= 7 and current.transaction_count > 0
    sufficient = history["observed_months"] >= 2
    return {
        "period": month,
        "historical_months": history["months"],
        "estimate": True,
        "method": "Month-end uses elapsed daily pace after seven days. Future months use the average of completed months, including zero entries.",
        "recorded_expenses_paise": current.expense_paise,
        "month_end_expenses_paise": round_paise(Decimal(current.expense_paise * end.day) / reference.day) if enough_days else None,
        "future_monthly_expenses_paise": history.get("average_expenses_paise") if sufficient else None,
        "future_monthly_savings_paise": history.get("average_savings_paise") if sufficient else None,
        "warning": None if enough_days and sufficient else "Some estimates are unavailable because the ledger has too little history.",
    }


def financial_plan(db: Session, user_id: str, reference: date, spec: Plan, priority: str) -> dict:
    history = historical_basis(db, user_id, reference, spec.history_months)
    current_month = reference.isoformat()[:7]
    budgets = month_budgets(db, user_id, current_month)
    result = {
        **history,
        "method": "Averages use completed calendar months. Proposed limits are estimates based on recorded cash flow.",
        "current_month": current_month,
        "current_budget_capacity_paise": next((x.remaining_paise for x in budgets if x.category == "Overall"), None),
        "current_budget_usage_percent": {x.category: x.used_percent for x in budgets},
        "priority": priority,
    }
    if history["observed_months"] < 2:
        return {**result, "warning": "At least two months with transactions are needed for a personalized plan."}
    income = history["average_income_paise"]
    baseline = history["average_expenses_paise"]
    target = rupees_to_paise(spec.target) if spec.target is not None else max(0, history["average_savings_paise"])
    months_left = None
    if spec.target_date is not None:
        if spec.target_date <= reference:
            return {**result, "warning": "The target date must be in the future."}
        months_left = max(1, (spec.target_date.year - reference.year) * 12 + spec.target_date.month - reference.month)
    required = (target + months_left - 1) // months_left if months_left else target
    limit = max(0, min(baseline, income - required))
    category_averages = history["category_averages_paise"]
    category_total = sum(category_averages.values())
    if priority == "reduce_spending":
        candidates = sorted(category_averages, key=lambda name: (name not in FLEXIBLE_CATEGORIES, -category_averages[name], name))
        category_limits = dict(category_averages)
        remaining_cut = max(0, category_total - limit)
        for name in candidates:
            cut = min(category_limits[name], remaining_cut)
            category_limits[name] -= cut
            remaining_cut -= cut
        allocation = "Reductions apply to flexible categories first. Review essential expenses before adopting any limit."
    else:
        category_limits = {name: amount * limit // category_total for name, amount in category_averages.items()} if category_total else {}
        allocation = "Proposed category limits follow each category's historical share of expenses."
    reduction = max(0, baseline - limit)
    proposed = rupees_to_paise(spec.proposed_income) if spec.proposed_income else 0
    return {
        **result,
        "target_paise": target,
        "target_date": spec.target_date,
        "months_left": months_left,
        "required_monthly_paise": required,
        "available_monthly_savings_paise": max(0, income - baseline),
        "recommended_budget_paise": limit,
        "expected_monthly_savings_paise": income - limit,
        "required_reduction_paise": reduction,
        "category_limits_paise": category_limits,
        "category_allocation": allocation,
        "category_reductions_paise": {name: category_averages[name] - amount for name, amount in category_limits.items()},
        "achievable_at_current_pace": income - baseline >= required,
        "possible_at_estimated_limits": income >= required,
        "estimated_completion_months_at_current_pace": (target + (income - baseline) - 1) // (income - baseline) if income > baseline else None,
        "proposed_one_time_income_paise": proposed,
        "estimated_current_month_capacity_with_proposed_income_paise": income - baseline + proposed,
        "warning": "The income scenario is hypothetical. Limits and proposed savings assume spending changes and are subject to actual cash flow.",
    }


def unusual_expenses(db: Session, user_id: str, start: date, end: date, limit: int) -> dict:
    rows = ledger_page(db, user_id, LedgerQuery(kind="expense", start=start, end=end, page_size=limit))
    categories: dict[str, list[int]] = {}
    for row in rows.items:
        categories.setdefault(row.category, []).append(row.amount_paise)
    baseline = {name: median(values) for name, values in categories.items() if len(values) >= 3}
    outliers = [row for row in rows.items if row.category in baseline and row.amount_paise > baseline[row.category] * 2]
    return {
        "method": "Above twice the category median of at least three transactions in the most recent records in the period.",
        "start": start,
        "end": end,
        "sample_size": len(rows.items),
        "truncated": rows.total > len(rows.items),
        "rows": outliers,
        "enough_data": bool(baseline),
    }
