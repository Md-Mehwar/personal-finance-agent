from datetime import date, datetime
from uuid import uuid4

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.security import utc_now
from app.models.ledger import OwnedRecord, RequestIdentity


class SavingsGoal(OwnedRecord, RequestIdentity, Base):
    __tablename__ = "savings_goals"
    __table_args__ = (
        CheckConstraint("target_paise > 0 AND initial_paise >= 0", name="ck_goal_amounts"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_goal_user_idempotency"),
    )

    name: Mapped[str] = mapped_column(String(120))
    target_date: Mapped[date] = mapped_column(Date)
    target_paise: Mapped[int] = mapped_column(BigInteger)
    initial_paise: Mapped[int] = mapped_column(BigInteger)
    description: Mapped[str | None] = mapped_column(String(1000))
    completed: Mapped[bool] = mapped_column(default=False)


class Contribution(OwnedRecord, RequestIdentity, Base):
    __tablename__ = "savings_contributions"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="ck_contribution_positive"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_contribution_user_idempotency"),
        Index("ix_contributions_goal_date", "goal_id", "date"),
    )

    goal_id: Mapped[str] = mapped_column(ForeignKey("savings_goals.id", ondelete="CASCADE"))
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    date: Mapped[date] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(String(1000))


class RecurringSchedule(OwnedRecord, RequestIdentity, Base):
    __tablename__ = "recurring_schedules"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="ck_recurring_positive"),
        CheckConstraint("end_date IS NULL OR end_date >= start_date", name="ck_recurring_dates"),
        CheckConstraint("kind IN ('income', 'expense')", name="ck_recurring_kind"),
        CheckConstraint("frequency IN ('weekly', 'monthly', 'quarterly', 'yearly')", name="ck_recurring_frequency"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_recurring_user_idempotency"),
        Index("ix_recurring_user_due", "user_id", "next_due_date"),
    )

    description: Mapped[str] = mapped_column(String(240))
    kind: Mapped[str] = mapped_column(String(7))
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    category: Mapped[str] = mapped_column(String(40))
    frequency: Mapped[str] = mapped_column(String(12))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    next_due_date: Mapped[date | None] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(default=True)


class RecurringOccurrence(Base):
    __tablename__ = "recurring_occurrences"
    __table_args__ = (
        UniqueConstraint("schedule_id", "due_date", name="uq_recurring_occurrence"),
        CheckConstraint("kind IN ('income', 'expense')", name="ck_occurrence_kind"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    schedule_id: Mapped[str] = mapped_column(ForeignKey("recurring_schedules.id", ondelete="CASCADE"))
    due_date: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(7))
    transaction_id: Mapped[str] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
