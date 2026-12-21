from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from hashlib import sha256
from typing import TYPE_CHECKING

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agent.schemas import Action, ApprovalView, Decision, ProposalInput
from app.api import expenses, ledger, planning
from app.api.finance_deps import reject
from app.core.security import utc_now
from app.models.agent import Approval, Message
from app.models.expense import Expense
from app.models.ledger import Budget, Income
from app.models.planning import Contribution, RecurringSchedule, SavingsGoal
from app.models.user import User
from app.schemas.expense import ExpenseCreate
from app.schemas.ledger import IncomeInput
from app.services.analytics import summarize
from app.services.ledger import month_budgets
from app.services.money import rupees_to_paise
from app.services.monthly import parse_month
from app.services.planning import goals_for

if TYPE_CHECKING:
    from app.agent.tools import ToolContext


ACTION = TypeAdapter(Action)
MODELS = {
    "expense": Expense, "income": Income, "budget": Budget,
    "goal": SavingsGoal, "schedule": RecurringSchedule, "contribution": Contribution,
}
TARGETS = {
    "update_expense": {"expense"}, "update_income": {"income"}, "delete_transaction": {"expense", "income"},
    "update_budget": {"budget"}, "add_contribution": {"goal"},
    "update_schedule": {"schedule"}, "confirm_schedule": {"schedule"},
}
FIELDS = {
    "expense": ("description", "amount_paise", "expense_date", "category"),
    "income": ("description", "amount_paise", "income_date", "category", "notes"),
    "budget": ("month", "category", "amount_paise"),
    "goal": ("name", "target_paise", "target_date", "initial_paise", "description", "completed"),
    "schedule": ("description", "kind", "amount_paise", "category", "frequency", "start_date", "end_date", "next_due_date", "active"),
    "contribution": ("goal_id", "amount_paise", "date", "notes"),
}
ACTION_KIND = {
    "create_expense": "expense", "update_expense": "expense", "create_income": "income", "update_income": "income",
    "create_budget": "budget", "update_budget": "budget", "create_goal": "goal", "add_contribution": "contribution",
    "create_schedule": "schedule", "update_schedule": "schedule",
}


def record_for(db: Session, kind: str, record_id: str, user_id: str, *, lock: bool = False):
    model = MODELS[kind]
    statement = select(model).where(model.id == record_id, model.user_id == user_id).execution_options(populate_existing=True)
    return db.scalar(statement.with_for_update() if lock else statement)


def record_fields(kind: str, record) -> dict:
    return jsonable_encoder({name: getattr(record, name) for name in FIELDS[kind]})


def proposed_fields(action: Action, target_id: str | None = None) -> dict:
    if action.action == "delete_transaction":
        return {}
    data = action.data.model_dump()
    for name in ("amount", "target", "initial"):
        if name in data:
            amount = data.pop(name)
            data[f"{name}_paise"] = rupees_to_paise(amount) if amount else 0
    if action.action == "add_contribution":
        data["goal_id"] = target_id
    return jsonable_encoder(data)


def fingerprint(db: Session, target: dict, row, user_id: str, reference: date) -> str:
    fields = record_fields(target["kind"], row)
    fields["updated_at"] = row.updated_at
    if target["kind"] == "goal":
        fields["saved_paise"] = goals_for(db, user_id, reference, row.id)[0].saved_paise
    return sha256(json.dumps(jsonable_encoder(fields), sort_keys=True).encode()).hexdigest()


def stage(ctx: ToolContext, spec: ProposalInput) -> dict:
    actions, previews, targets = [], [], []
    signatures, occupied = set(), set()
    for action in spec.actions:
        target = None
        current = None
        if action.action in TARGETS:
            selected = ctx.references.get(action.ref)
            if selected is None or selected.kind not in TARGETS[action.action]:
                raise ValueError("Find the exact affected record in this turn")
            if selected.kind in {"expense", "income"} and not selected.unambiguous:
                raise ValueError("Multiple transactions match. Ask the user to identify one by date, amount, or description")
            key = (selected.kind, selected.id)
            if key in occupied:
                raise ValueError("A batch can contain only one change to each existing record")
            occupied.add(key)
            row = record_for(ctx.db, selected.kind, selected.id, ctx.user_id)
            if row is None:
                raise ValueError("The record is no longer available")
            current = record_fields(selected.kind, row)
            target = {"id": selected.id, "kind": selected.kind}
            target["fingerprint"] = fingerprint(ctx.db, target, row, ctx.user_id, ctx.today)
            if action.action == "confirm_schedule" and (
                not row.active or row.next_due_date != action.data.due_date or action.data.due_date > ctx.today
            ):
                raise ValueError("The selected occurrence must be due and active")
            if action.action in {"update_expense", "update_income"}:
                if not action.data.model_fields_set:
                    raise ValueError("Specify what to change")
                prior = dict(current)
                prior["amount"] = Decimal(prior.pop("amount_paise")) / 100
                schema = ExpenseCreate if action.action == "update_expense" else IncomeInput
                resolved = schema.model_validate(prior | action.data.model_dump(exclude_unset=True))
                action = ACTION.validate_python({"action": action.action, "ref": action.ref, "data": resolved.model_dump()})
        change = proposed_fields(action, target["id"] if target else None)
        if any(change.get(key, "") > ctx.today.isoformat() for key in ("expense_date", "income_date", "date")):
            raise ValueError("Transactions and contributions must be dated today or earlier")
        if action.action == "create_goal" and action.data.target_date <= ctx.today:
            raise ValueError("A new savings goal needs a future target date")
        signature = json.dumps([action.action, change], sort_keys=True)
        if target is None and signature in signatures:
            raise ValueError("The batch contains a duplicate creation")
        signatures.add(signature)
        previews.append({
            "action": action.action,
            "before": current,
            "after": {key: value for key, value in change.items() if key != "goal_id"} or None,
            "destructive": action.action == "delete_transaction",
        })
        actions.append(action.model_dump(mode="json"))
        targets.append(target)
    return {"actions": actions, "preview": previews, "snapshots": targets, "check_budget": spec.check_budget}


def execute(db: Session, user: User, action: Action, target: dict | None, key: str) -> dict:
    name = action.action
    record_id = target["id"] if target else None
    if name == "delete_transaction":
        delete = ledger.delete_expense if target["kind"] == "expense" else ledger.delete_income
        delete(record_id, user, db, "")
        if record_for(db, target["kind"], record_id, user.id) is not None:
            raise ValueError("Deletion could not be verified")
        return {"action": name, "kind": target["kind"], "record_id": record_id}

    if name == "confirm_schedule":
        schedule = record_for(db, "schedule", record_id, user.id)
        occurrence = planning.confirm_schedule(record_id, action.data, user, db, "")
        actual = record_for(db, occurrence.kind, occurrence.transaction_id, user.id)
        date_field = "expense_date" if occurrence.kind == "expense" else "income_date"
        if (
            actual is None or actual.amount_paise != schedule.amount_paise or actual.category != schedule.category
            or getattr(actual, date_field) != action.data.due_date or actual.description != schedule.description
        ):
            raise ValueError("Recurring transaction could not be verified")
        return {"action": name, "kind": occurrence.kind, "record_id": actual.id,
                "amount_paise": actual.amount_paise, "date": action.data.due_date.isoformat()}

    data = action.data
    match name:
        case "create_expense":
            result = expenses.create_expense(data, user, "", db, key)
        case "create_income":
            result = ledger.create_income(data, user, db, "", key)
        case "update_expense":
            result = ledger.edit_expense(record_id, ExpenseCreate.model_validate(data.model_dump(mode="json")), user, db, "")
        case "update_income":
            result = ledger.edit_income(record_id, IncomeInput.model_validate(data.model_dump()), user, db, "")
        case "create_budget":
            result = ledger.create_budget(data, user, db, "")
        case "update_budget":
            result = ledger.edit_budget(record_id, data, user, db, "")
        case "create_goal":
            result = planning.create_goal(data, user, db, "", key)
        case "add_contribution":
            result = planning.add_contribution(record_id, data, user, db, "", key)
        case "create_schedule":
            result = planning.create_schedule(data, user, db, "", key)
        case "update_schedule":
            result = planning.edit_schedule(record_id, data, user, db, "")
        case _:
            raise ValueError("Unsupported action")

    kind = ACTION_KIND[name]
    actual = record_for(db, kind, result.id, user.id)
    if actual is None:
        raise ValueError("Mutation could not be verified")
    fields = record_fields(kind, actual)
    if any(fields.get(field) != value for field, value in proposed_fields(action, record_id).items()):
        raise ValueError("Saved record does not match the approval")
    return {"action": name, "kind": kind, "record_id": actual.id,
            **{field: value for field, value in fields.items() if field.endswith("_paise") or field in {"category", "month", "date", "expense_date", "income_date"}}}


def view(approval: Approval) -> ApprovalView:
    status = "expired" if approval.status == "pending" and approval.expires_at <= utc_now() else approval.status
    change = {"expenses_paise": 0, "income_paise": 0}
    for item in approval.preview:
        before, after = item["before"] or {}, item["after"] or {}
        if item["action"] == "confirm_schedule":
            key = "expenses_paise" if before["kind"] == "expense" else "income_paise"
            change[key] += before["amount_paise"]
        for field, key in (("expense_date", "expenses_paise"), ("income_date", "income_paise")):
            change[key] += (after["amount_paise"] if field in after else 0) - (before["amount_paise"] if field in before else 0)
    return ApprovalView(id=approval.id, status=status, expires_at=approval.expires_at,
                        preview=approval.preview, ledger_change={key: value for key, value in change.items() if value},
                        result=approval.result if approval.status != "pending" else None)


def verified_summary(work: Session, user_id: str, records: list[dict], reference: date) -> tuple[list[dict], list[dict]]:
    months = {row[key][:7] for row in records for key in ("expense_date", "income_date", "date") if key in row}
    if not months:
        months.add(reference.isoformat()[:7])
    budgets, totals = [], []
    for month in sorted(months):
        start, end = parse_month(month)
        figures = summarize(work, user_id, start, end)
        totals.append({"month": month, **figures.model_dump(exclude={"daily", "highest_spending_day", "start", "end"})})
        budgets.extend(item.model_dump(exclude={"id"}) for item in month_budgets(
            work, user_id, month, spending=figures.category_totals, total=figures.expense_paise, limit=20,
        ))
    return budgets, totals


def decide(db: Session, user: User, approval_id: str, decision: Decision, reference: date) -> ApprovalView:
    owner = (Approval.id == approval_id, Approval.user_id == user.id)
    approval = db.scalar(select(Approval).where(*owner))
    if approval is None:
        reject(404, "not_found", "This proposal was not found.")
    if approval.status != "pending":
        return view(approval)
    if approval.expires_at <= utc_now():
        return view(approval)
    if decision.decision == "approve" and any(x["destructive"] for x in approval.preview) and not decision.confirm_destructive:
        reject(422, "confirmation_required", "Confirm the listed deletions before approving.")

    claimed = db.execute(update(Approval).where(*owner, Approval.status == "pending", Approval.expires_at > utc_now())
                         .values(status="executing").execution_options(synchronize_session=False))
    db.refresh(approval)
    if claimed.rowcount != 1:
        return view(approval)

    status, response = "rejected", {"message": "Proposal rejected."}
    if decision.decision == "approve":
        try:
            with db.begin_nested():
                with Session(bind=db.connection(), join_transaction_mode="create_savepoint", expire_on_commit=False) as work:
                    actions = [ACTION.validate_python(action) for action in approval.actions]
                    for target in sorted((item for item in approval.snapshots if item), key=lambda item: (item["kind"], item["id"])):
                        row = record_for(work, target["kind"], target["id"], user.id, lock=True)
                        if row is None or fingerprint(work, target, row, user.id, reference) != target["fingerprint"]:
                            raise ValueError("The affected record changed after the proposal.")
                    results = [execute(work, user, action, target, f"agent-{approval.id}-{index}") for index, (action, target)
                               in enumerate(zip(actions, approval.snapshots, strict=True))]
                    budget_summary, totals = verified_summary(work, user.id, results, reference) if (approval.result or {}).get("check_budget") else ([], [])
                    work.commit()
            status = "completed"
            response = {"message": "Approved changes were saved and verified.", "records": results,
                        "budgets": budget_summary, "monthly_totals": totals}
        except (HTTPException, IntegrityError, ValidationError, ValueError):
            status = "failed"
            response = {"message": "The batch was rolled back. A record changed or a proposed action is no longer valid. Prepare a new proposal."}

    approval.status = status
    approval.result = response
    db.add(Message(conversation_id=approval.conversation_id, role="event", text=response["message"],
                   details={"approval_id": approval.id, "status": status}))
    db.commit()
    return view(approval)
