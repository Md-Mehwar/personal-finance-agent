from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import String, cast, func, select
from sqlalchemy.orm import Session

from app.models.account_tools import Notification, UserPreference
from app.models.expense import Expense
from app.models.ledger import Budget
from app.models.planning import RecurringSchedule
from app.schemas.account_tools import NotificationList, Preferences
from app.services.financial_insights import goal_pace_signals, spending_signals
from app.services.ledger import budget_status
from app.services.planning import goals_for
from app.services.records import insert_for


def preferences_for(db: Session, user_id: str) -> Preferences:
    row = db.get(UserPreference, user_id)
    return Preferences(**{key: getattr(row, key) for key in Preferences.model_fields}) if row else Preferences()


def budget_events(db: Session, user_id: str):
    month = func.substr(cast(Expense.expense_date, String), 1, 7)
    budgets = db.scalars(select(Budget).where(Budget.user_id == user_id)).all()
    if not budgets:
        return
    rows = db.execute(
        select(month, Expense.category, func.sum(Expense.amount_paise))
        .where(Expense.user_id == user_id, month.in_(select(Budget.month).where(Budget.user_id == user_id)))
        .group_by(month, Expense.category)
    )
    amounts = defaultdict(int)
    for period, category, amount in rows:
        amounts[period, category] += int(amount)
        amounts[period, "Overall"] += int(amount)
    labels = {"approaching": "is approaching its limit", "reached": "has reached its limit", "exceeded": "has exceeded its limit"}
    for budget in budgets:
        state = budget_status(amounts[budget.month, budget.category], budget.amount_paise)
        if state != "normal":
            yield f"budget:{budget.id}:{budget.month}:{budget.category}:{state}", f"{budget.category} budget for {budget.month} {labels[state]}.", "/budgets"


def recurring_events(db: Session, user_id: str, reference: date):
    rows = db.scalars(select(RecurringSchedule).where(
        RecurringSchedule.user_id == user_id, RecurringSchedule.active.is_(True),
        RecurringSchedule.next_due_date <= reference + timedelta(days=7),
    ))
    for schedule in rows:
        state = "overdue" if schedule.next_due_date < reference else "upcoming"
        when = "was due" if state == "overdue" else "is due"
        yield f"recurring:{schedule.id}:{schedule.next_due_date}:{state}", f"{schedule.description} {when} on {schedule.next_due_date}.", "/recurring"


def goal_events(db: Session, user_id: str, reference: date):
    for goal in goals_for(db, user_id, reference):
        if goal.completed:
            yield f"goal:{goal.id}:completed", f"You completed your “{goal.name}” savings goal.", "/goals"
        elif not goal.expired and goal.days_remaining <= 7:
            yield f"goal:{goal.id}:{goal.target_date}:upcoming", f"Your “{goal.name}” savings goal is due on {goal.target_date}.", "/goals"


def materialize_notifications(db: Session, user_id: str, reference: date) -> NotificationList:
    prefs = preferences_for(db, user_id)
    events = []
    if prefs.budget_notifications:
        events.extend(budget_events(db, user_id))
        events.extend(spending_signals(db, user_id, reference.isoformat()[:7], reference))
    if prefs.recurring_notifications:
        events.extend(recurring_events(db, user_id, reference))
    if prefs.goal_notifications:
        events.extend(goal_events(db, user_id, reference))
        events.extend(goal_pace_signals(db, user_id, reference))
    if events:
        existing = set(db.scalars(select(Notification.event_key).where(Notification.user_id == user_id)))
        pending = [{"user_id": user_id, "event_key": key, "message": message, "destination": page}
                   for key, message, page in events if key not in existing]
        if pending:
            # Batch execution limits SQLite's bind list and safely coalesces concurrent refreshes.
            statement = insert_for(db, Notification).on_conflict_do_nothing(index_elements=["user_id", "event_key"])
            db.execute(statement, pending)
            db.commit()
    account = Notification.user_id == user_id
    rows = db.scalars(select(Notification).where(account).order_by(Notification.created_at.desc(), Notification.id.desc()).limit(100))
    unread = db.scalar(select(func.count()).select_from(Notification).where(account, Notification.read_at.is_(None)))
    return NotificationList(items=list(rows), unread=unread or 0)
