from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.planning import SavingsGoal
from app.services.analytics import compare_months, summarize
from app.services.ledger import month_budgets
from app.services.money import format_rupees
from app.services.monthly import parse_month
from app.services.planning import goals_for


def spending_signals(db: Session, owner: str, month: str, reference: date) -> list[tuple[str, str, str]]:
    compared = compare_months(db, owner, month, reference)
    current = compared.current
    signals = []
    if compared.expense_change_percent is not None and compared.expense_change_percent >= 15:
        comparison_period = "matching days" if compared.matched_days else "full months"
        signals.append((f"insight:{month}:expense-rise", f"Recorded expenses rose {compared.expense_change_percent:g}% across {comparison_period}.", "/analytics"))
    if current.income_paise and current.expense_paise * 5 >= current.income_paise * 4:
        signals.append((f"insight:{month}:near-income", "Recorded expenses reached at least 80% of recorded income.", "/analytics"))
    for category, current_amount in compared.current_categories.items():
        previous_amount = compared.previous_categories.get(category, 0)
        if previous_amount and current_amount >= previous_amount * 2 and current_amount - previous_amount >= 10_000:
            signals.append((f"insight:{month}:category:{category}", f"{category} spending is at least twice the comparison period.", "/analytics"))
    return signals


def goal_pace_signals(db: Session, owner: str, reference: date) -> list[tuple[str, str, str]]:
    goals = goals_for(db, owner, reference, limit=20)
    if not goals:
        return []
    dates = dict(db.execute(select(SavingsGoal.id, SavingsGoal.created_at).where(
        SavingsGoal.user_id == owner, SavingsGoal.id.in_([goal.id for goal in goals]),
    )).all())
    signals = []
    for goal in goals:
        created = dates[goal.id].date()
        elapsed, window = (reference - created).days, (goal.target_date - created).days
        if goal.completed or window <= 0 or elapsed < 7:
            continue
        expected = goal.initial_paise + (goal.target_paise - goal.initial_paise) * min(elapsed, window) // window
        if goal.saved_paise < expected:
            signals.append((f"insight:goal:{goal.id}:{reference:%Y-%m}",
                            f"Your “{goal.name}” goal is behind a straight-line savings schedule.", "/goals"))
    return signals


def dashboard_insights(db: Session, owner: str, month: str, reference: date) -> list[dict]:
    start, end = parse_month(month)
    summary = summarize(db, owner, start, end)
    signals = spending_signals(db, owner, month, reference) + goal_pace_signals(db, owner, reference)
    for budget in month_budgets(db, owner, month, spending=summary.category_totals, total=summary.expense_paise, limit=20):
        if budget.status == "exceeded":
            signals.append((f"budget:{budget.id}", f"{budget.category} is {format_rupees(budget.exceeded_paise)} over budget.", "/budgets"))
        elif budget.status != "normal":
            signals.append((f"budget:{budget.id}", f"{budget.category} has used {budget.used_percent:g}% of its budget.", "/budgets"))
    return [{"id": key, "message": message, "path": path} for key, message, path in signals]
