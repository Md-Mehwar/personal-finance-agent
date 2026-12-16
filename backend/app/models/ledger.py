from datetime import date, datetime
from uuid import uuid4

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.security import utc_now


class OwnedRecord:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)


class RequestIdentity:
    idempotency_key: Mapped[str | None] = mapped_column(String(80))
    request_hash: Mapped[str | None] = mapped_column(String(64))


class Income(OwnedRecord, RequestIdentity, Base):
    __tablename__ = "incomes"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="ck_income_positive"),
        UniqueConstraint("user_id", "idempotency_key", name="uq_income_user_idempotency"),
        Index("ix_incomes_user_date", "user_id", "income_date"),
    )

    description: Mapped[str] = mapped_column(String(240))
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    income_date: Mapped[date] = mapped_column(Date)
    category: Mapped[str] = mapped_column(String(40))
    notes: Mapped[str | None] = mapped_column(String(1000))


class Budget(OwnedRecord, Base):
    __tablename__ = "budgets"
    __table_args__ = (
        CheckConstraint("amount_paise > 0", name="ck_budget_positive"),
        UniqueConstraint("user_id", "month", "category", name="uq_budget_user_month_category"),
    )

    month: Mapped[str] = mapped_column(String(7))
    category: Mapped[str] = mapped_column(String(40))
    amount_paise: Mapped[int] = mapped_column(BigInteger)
