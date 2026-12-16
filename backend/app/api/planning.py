from hashlib import sha256

from fastapi import APIRouter, Response
from sqlalchemy import func, select

from app.api.finance_deps import Account, CSRF, RequestKey, Store, reject, today
from app.models.planning import Contribution, RecurringOccurrence, RecurringSchedule, SavingsGoal
from app.schemas.planning import ConfirmOccurrence, ContributionInput, ContributionRead, GoalInput, GoalRead, OccurrenceRead, ScheduleInput, ScheduleRead, SetActive
from app.services.money import rupees_to_paise
from app.services.planning import confirm_due, goals_for, next_occurrence, next_with_end, schedule_view
from app.services.records import create_once, owned

router = APIRouter(tags=["savings and recurring transactions"])


def goal_fields(payload: GoalInput):
    return {**payload.model_dump(exclude={"initial", "target"}), "initial_paise": int(payload.initial * 100),
            "target_paise": rupees_to_paise(payload.target)}


@router.get("/goals", response_model=list[GoalRead])
def goals(user: Account, db: Store):
    return goals_for(db, user.id, today())


@router.post("/goals", response_model=GoalRead, status_code=201)
def create_goal(payload: GoalInput, user: Account, db: Store, _csrf: CSRF, key: RequestKey):
    record = create_once(db, SavingsGoal, user.id, key, payload, **goal_fields(payload))
    return goals_for(db, user.id, today(), record.id)[0]


@router.put("/goals/{goal_id}", response_model=GoalRead)
def edit_goal(goal_id: str, payload: GoalInput, user: Account, db: Store, _csrf: CSRF):
    record = owned(db, SavingsGoal, user.id, goal_id)
    for field, value in goal_fields(payload).items():
        setattr(record, field, value)
    db.commit()
    return goals_for(db, user.id, today(), goal_id)[0]


@router.delete("/goals/{goal_id}", status_code=204)
def delete_goal(goal_id: str, user: Account, db: Store, _csrf: CSRF):
    db.delete(owned(db, SavingsGoal, user.id, goal_id))
    db.commit()
    return Response(status_code=204)


def contribution_fields(payload: ContributionInput):
    if payload.date > today():
        reject(422, "invalid_date", "A contribution cannot be dated in the future.")
    return {**payload.model_dump(exclude={"amount"}), "amount_paise": rupees_to_paise(payload.amount)}


def owned_contribution(db, user_id: str, goal_id: str, contribution_id: str) -> Contribution:
    record = owned(db, Contribution, user_id, contribution_id)
    if record.goal_id != goal_id:
        reject(404, "not_found", "This contribution was not found.")
    return record


@router.get("/goals/{goal_id}/contributions", response_model=list[ContributionRead])
def contributions(goal_id: str, user: Account, db: Store):
    owned(db, SavingsGoal, user.id, goal_id)
    return db.scalars(select(Contribution).where(Contribution.user_id == user.id, Contribution.goal_id == goal_id)
                      .order_by(Contribution.date.desc(), Contribution.created_at.desc())).all()


@router.post("/goals/{goal_id}/contributions", response_model=ContributionRead, status_code=201)
def add_contribution(goal_id: str, payload: ContributionInput, user: Account, db: Store, _csrf: CSRF, key: RequestKey):
    owned(db, SavingsGoal, user.id, goal_id)
    # Separate identical request IDs used on different goals while keeping the database constraint account-scoped.
    scoped_key = sha256(f"{goal_id}:{key}".encode()).hexdigest()
    return create_once(db, Contribution, user.id, scoped_key, payload, goal_id=goal_id, **contribution_fields(payload))


@router.put("/goals/{goal_id}/contributions/{contribution_id}", response_model=ContributionRead)
def edit_contribution(goal_id: str, contribution_id: str, payload: ContributionInput, user: Account, db: Store, _csrf: CSRF):
    record = owned_contribution(db, user.id, goal_id, contribution_id)
    for field, value in contribution_fields(payload).items():
        setattr(record, field, value)
    db.commit()
    return record


@router.delete("/goals/{goal_id}/contributions/{contribution_id}", status_code=204)
def remove_contribution(goal_id: str, contribution_id: str, user: Account, db: Store, _csrf: CSRF):
    db.delete(owned_contribution(db, user.id, goal_id, contribution_id))
    db.commit()
    return Response(status_code=204)


def schedule_fields(payload: ScheduleInput):
    return {**payload.model_dump(exclude={"amount"}), "amount_paise": rupees_to_paise(payload.amount)}


@router.get("/recurring", response_model=list[ScheduleRead])
def schedules(user: Account, db: Store):
    records = db.scalars(select(RecurringSchedule).where(RecurringSchedule.user_id == user.id)
                         .order_by(RecurringSchedule.next_due_date.asc().nulls_last(), RecurringSchedule.description)).all()
    reference = today()
    return [schedule_view(record, reference) for record in records]


@router.post("/recurring", response_model=ScheduleRead, status_code=201)
def create_schedule(payload: ScheduleInput, user: Account, db: Store, _csrf: CSRF, key: RequestKey):
    record = create_once(db, RecurringSchedule, user.id, key, payload, **schedule_fields(payload), next_due_date=payload.start_date)
    return schedule_view(record, today())


@router.put("/recurring/{schedule_id}", response_model=ScheduleRead)
def edit_schedule(schedule_id: str, payload: ScheduleInput, user: Account, db: Store, _csrf: CSRF):
    row = owned(db, RecurringSchedule, user.id, schedule_id)
    last_due = db.scalar(select(func.max(RecurringOccurrence.due_date)).where(RecurringOccurrence.schedule_id == schedule_id))
    next_date = next_occurrence(payload.start_date, payload.frequency, last_due) if last_due else payload.start_date
    for field, value in schedule_fields(payload).items():
        setattr(row, field, value)
    row.next_due_date = next_with_end(next_date, payload.end_date)
    db.commit()
    return schedule_view(row, today())


@router.patch("/recurring/{schedule_id}/status", response_model=ScheduleRead)
def set_schedule_status(schedule_id: str, payload: SetActive, user: Account, db: Store, _csrf: CSRF):
    row = owned(db, RecurringSchedule, user.id, schedule_id)
    if payload.active and row.next_due_date is None:
        reject(409, "schedule_ended", "Update this schedule's dates before resuming it.")
    row.active = payload.active
    db.commit()
    return schedule_view(row, today())


@router.delete("/recurring/{schedule_id}", status_code=204)
def delete_schedule(schedule_id: str, user: Account, db: Store, _csrf: CSRF):
    db.delete(owned(db, RecurringSchedule, user.id, schedule_id))
    db.commit()
    return Response(status_code=204)


@router.post("/recurring/{schedule_id}/confirm", response_model=OccurrenceRead)
def confirm_schedule(schedule_id: str, payload: ConfirmOccurrence, user: Account, db: Store, _csrf: CSRF):
    return confirm_due(db, owned(db, RecurringSchedule, user.id, schedule_id), payload.due_date, today())
