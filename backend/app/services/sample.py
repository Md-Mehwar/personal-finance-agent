from datetime import date, timedelta

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.api.finance_deps import reject
from app.core.security import utc_now
from app.models.account_tools import SampleLedger
from app.models.expense import Expense
from app.models.ledger import Budget, Income
from app.models.planning import RecurringSchedule, SavingsGoal
from app.services.records import insert_for


def available(db: Session, owner: str) -> bool:
    tables = (SampleLedger, Income, Expense, Budget, SavingsGoal, RecurringSchedule)
    return not any(db.execute(select(*(exists().where(model.user_id == owner) for model in tables))).one())


def populate(db: Session, owner: str, reference: date) -> None:
    if not available(db, owner):
        reject(409, "sample_unavailable", "Sample data is available once for an empty account.")
    claim = insert_for(db, SampleLedger).values(user_id=owner).on_conflict_do_nothing()
    if db.execute(claim.returning(SampleLedger.user_id)).scalar_one_or_none() is None:
        reject(409, "sample_unavailable", "Sample data has already been added.")
    created = utc_now()
    db.add_all([
        Income(user_id=owner, description="Sample salary", income_date=reference.replace(day=1),
               category="Salary", amount_paise=5_500_000),
        Expense(user_id=owner, created_at=created, description="Sample groceries", expense_date=reference,
                category="Groceries", amount_paise=185_000),
        Expense(user_id=owner, created_at=created, description="Sample transit pass", expense_date=reference,
                category="Transportation", amount_paise=95_000),
        Expense(user_id=owner, created_at=created, description="Sample rent", expense_date=reference.replace(day=1),
                category="Bills and Utilities", amount_paise=1_500_000),
        Budget(user_id=owner, month=reference.isoformat()[:7], category="Overall", amount_paise=3_000_000),
        SavingsGoal(user_id=owner, name="Sample emergency fund", target_date=reference + timedelta(days=180),
                    target_paise=6_000_000, initial_paise=1_200_000),
    ])
    db.commit()
