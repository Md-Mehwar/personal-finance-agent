from calendar import monthrange
from datetime import date, timedelta
from uuid import uuid4

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.finance_deps import reject
from app.core.security import utc_now
from app.models.expense import Expense
from app.models.ledger import Income
from app.models.planning import Contribution, RecurringOccurrence, RecurringSchedule, SavingsGoal
from app.schemas.planning import GoalRead, ScheduleRead
from app.services.ledger import percentage


def goal_view(goal: SavingsGoal, contributed: int, reference: date) -> GoalRead:
    saved = goal.initial_paise + contributed
    remaining = max(0, goal.target_paise - saved)
    days = (goal.target_date - reference).days
    complete = goal.completed or remaining == 0
    months = max(1, (goal.target_date.year - reference.year) * 12 + goal.target_date.month - reference.month)
    suggested = 0 if complete else (remaining + months - 1) // months if days >= 0 else None
    return GoalRead(
        id=goal.id, name=goal.name, description=goal.description, target_paise=goal.target_paise,
        target_date=goal.target_date, initial_paise=goal.initial_paise, saved_paise=saved,
        remaining_paise=remaining, progress_percent=percentage(saved, goal.target_paise),
        days_remaining=max(0, days), suggested_monthly_paise=suggested, completed=complete,
        manually_completed=goal.completed, expired=days < 0 and not complete,
    )


def goals_for(db: Session, user_id: str, reference: date, goal_id: str | None = None, *, limit: int | None = None) -> list[GoalRead]:
    contributions = select(Contribution.goal_id, func.sum(Contribution.amount_paise).label("total")).where(
        Contribution.user_id == user_id,
    ).group_by(Contribution.goal_id).subquery()
    statement = select(SavingsGoal, contributions.c.total).outerjoin(
        contributions, SavingsGoal.id == contributions.c.goal_id,
    ).where(SavingsGoal.user_id == user_id).order_by(SavingsGoal.target_date, SavingsGoal.id)
    if goal_id:
        statement = statement.where(SavingsGoal.id == goal_id)
    if limit is not None:
        statement = statement.limit(limit)
    return [goal_view(goal, int(total or 0), reference) for goal, total in db.execute(statement)]


def next_occurrence(start: date, frequency: str, after: date) -> date | None:
    if after < start:
        return start
    if frequency == "weekly":
        days = ((after - start).days // 7 + 1) * 7
        return start + timedelta(days=days) if days <= (date.max - start).days else None
    increment = {"monthly": 1, "quarterly": 3, "yearly": 12}[frequency]
    start_index = start.year * 12 + start.month - 1
    after_index = after.year * 12 + after.month - 1
    next_index = start_index + ((after_index - start_index) // increment) * increment
    year, month_offset = divmod(next_index, 12)
    candidate = date(year, month_offset + 1, min(start.day, monthrange(year, month_offset + 1)[1]))
    if candidate > after:
        return candidate
    year, month_offset = divmod(next_index + increment, 12)
    return date(year, month_offset + 1, min(start.day, monthrange(year, month_offset + 1)[1])) if year <= 9999 else None


def schedule_view(schedule: RecurringSchedule, reference: date) -> ScheduleRead:
    response = ScheduleRead.model_validate({
        **{key: getattr(schedule, key) for key in ScheduleRead.model_fields if key != "status"},
        "status": "ended" if schedule.next_due_date is None else "paused" if not schedule.active
        else "overdue" if schedule.next_due_date < reference else "due" if schedule.next_due_date == reference else "upcoming",
    })
    return response


def next_with_end(next_date: date | None, end_date: date | None) -> date | None:
    return None if next_date and end_date and next_date > end_date else next_date


def confirm_due(db: Session, schedule: RecurringSchedule, due: date, reference: date) -> RecurringOccurrence:
    previous = select(RecurringOccurrence).where(RecurringOccurrence.schedule_id == schedule.id, RecurringOccurrence.due_date == due)
    if existing := db.scalar(previous):
        return existing
    if not schedule.active or due > reference or schedule.next_due_date != due:
        reject(409, "occurrence_unavailable", "This schedule occurrence is not due or has already changed.")
    next_date = next_with_end(next_occurrence(schedule.start_date, schedule.frequency, due), schedule.end_date)
    changed = db.execute(
        update(RecurringSchedule)
        .where(RecurringSchedule.id == schedule.id, RecurringSchedule.user_id == schedule.user_id,
               RecurringSchedule.next_due_date == due, RecurringSchedule.active.is_(True),
               RecurringSchedule.updated_at == schedule.updated_at)
        .values(next_due_date=next_date, updated_at=utc_now())
        .execution_options(synchronize_session=False)
    )
    if changed.rowcount != 1:
        db.rollback()
        if existing := db.scalar(previous):
            return existing
        reject(409, "occurrence_unavailable", "The schedule changed. Reload and try again.")
    transaction_id = str(uuid4())
    fields = dict(id=transaction_id, user_id=schedule.user_id, description=schedule.description,
                  amount_paise=schedule.amount_paise, category=schedule.category)
    transaction = Expense(**fields, expense_date=due, created_at=utc_now()) if schedule.kind == "expense" else Income(**fields, income_date=due)
    occurrence = RecurringOccurrence(schedule_id=schedule.id, due_date=due, kind=schedule.kind, transaction_id=transaction_id)
    db.add_all([transaction, occurrence])
    db.commit()
    return occurrence
