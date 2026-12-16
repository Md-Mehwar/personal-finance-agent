from typing import Annotated

from fastapi import APIRouter, Query, Response
from sqlalchemy.exc import IntegrityError

from app.api.finance_deps import Account, CSRF, RequestKey, Store, reject, today
from app.models.expense import Expense
from app.models.ledger import Budget, Income
from app.schemas.expense import ExpenseCreate, ExpenseRead
from app.schemas.ledger import BudgetInput, BudgetRead, IncomeInput, IncomeRead, LedgerPage, LedgerQuery, Month
from app.services.ledger import budget_view, ledger_page, month_budgets
from app.services.monthly import get_monthly_spending
from app.services.money import rupees_to_paise
from app.services.records import create_once, owned

router = APIRouter(tags=["ledger and budgets"])


@router.get("/transactions", response_model=LedgerPage)
def transactions(filters: Annotated[LedgerQuery, Query()], user: Account, db: Store):
    return ledger_page(db, user.id, filters)


@router.get("/income", response_model=LedgerPage)
def incomes(filters: Annotated[LedgerQuery, Query()], user: Account, db: Store):
    return ledger_page(db, user.id, filters.model_copy(update={"kind": "income"}))


def income_fields(payload: IncomeInput) -> dict:
    if payload.income_date > today():
        reject(422, "invalid_date", "Income date cannot be in the future.")
    return {**payload.model_dump(exclude={"amount"}), "amount_paise": rupees_to_paise(payload.amount)}


@router.post("/income", status_code=201, response_model=IncomeRead)
def create_income(payload: IncomeInput, user: Account, db: Store, _csrf: CSRF, key: RequestKey):
    return create_once(db, Income, user.id, key, payload, **income_fields(payload))


@router.get("/income/{record_id}", response_model=IncomeRead)
def read_income(record_id: str, user: Account, db: Store):
    return owned(db, Income, user.id, record_id)


@router.put("/income/{record_id}", response_model=IncomeRead)
def edit_income(record_id: str, payload: IncomeInput, user: Account, db: Store, _csrf: CSRF):
    record = owned(db, Income, user.id, record_id)
    for key, value in income_fields(payload).items():
        setattr(record, key, value)
    db.commit()
    return record


@router.delete("/income/{record_id}", status_code=204)
def delete_income(record_id: str, user: Account, db: Store, _csrf: CSRF):
    db.delete(owned(db, Income, user.id, record_id))
    db.commit()
    return Response(status_code=204)


@router.put("/expenses/{record_id}", response_model=ExpenseRead)
def edit_expense(record_id: str, payload: ExpenseCreate, user: Account, db: Store, _csrf: CSRF):
    record = owned(db, Expense, user.id, record_id)
    if payload.expense_date > today():
        reject(422, "invalid_date", "Expense date cannot be in the future.")
    record.description = payload.description
    record.amount_paise = rupees_to_paise(payload.amount)
    record.expense_date = payload.expense_date
    record.category = payload.category.value
    db.commit()
    return record


@router.delete("/expenses/{record_id}", status_code=204)
def delete_expense(record_id: str, user: Account, db: Store, _csrf: CSRF):
    db.delete(owned(db, Expense, user.id, record_id))
    db.commit()
    return Response(status_code=204)


def save_budget(db: Store, record: Budget, payload: BudgetInput) -> BudgetRead:
    record.month = payload.month
    record.category = str(payload.category)
    record.amount_paise = rupees_to_paise(payload.amount)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        reject(409, "budget_exists", "There is already a budget for this category and month.")
    stats = get_monthly_spending(db, record.user_id, record.month)
    return budget_view(record, stats.category_totals, stats.total_paise)


@router.get("/budgets", response_model=list[BudgetRead])
def budgets(month: Month, user: Account, db: Store):
    return month_budgets(db, user.id, month)


@router.post("/budgets", status_code=201, response_model=BudgetRead)
def create_budget(payload: BudgetInput, user: Account, db: Store, _csrf: CSRF):
    record = Budget(user_id=user.id)
    db.add(record)
    return save_budget(db, record, payload)


@router.put("/budgets/{record_id}", response_model=BudgetRead)
def edit_budget(record_id: str, payload: BudgetInput, user: Account, db: Store, _csrf: CSRF):
    return save_budget(db, owned(db, Budget, user.id, record_id), payload)


@router.delete("/budgets/{record_id}", status_code=204)
def delete_budget(record_id: str, user: Account, db: Store, _csrf: CSRF):
    db.delete(owned(db, Budget, user.id, record_id))
    db.commit()
    return Response(status_code=204)
