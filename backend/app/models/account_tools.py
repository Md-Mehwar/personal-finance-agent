from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.security import utc_now
from app.models.ledger import OwnedRecord


class SampleLedger(Base):
    __tablename__ = "sample_ledgers"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)


class AuthLimit(Base):
    __tablename__ = "auth_limits"

    bucket: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    attempts: Mapped[int] = mapped_column(Integer)


class UserPreference(Base):
    __tablename__ = "user_preferences"
    __table_args__ = (CheckConstraint("dashboard_period IN ('current', 'previous')", name="ck_dashboard_period"),)

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    dashboard_period: Mapped[str] = mapped_column(String(8), default="current")
    budget_notifications: Mapped[bool] = mapped_column(default=True)
    recurring_notifications: Mapped[bool] = mapped_column(default=True)
    goal_notifications: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)


class Notification(OwnedRecord, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "event_key", name="uq_notification_user_event"),
        Index("ix_notifications_user_read", "user_id", "read_at"),
    )

    event_key: Mapped[str] = mapped_column(String(160))
    message: Mapped[str] = mapped_column(String(300))
    destination: Mapped[str] = mapped_column(String(24))
    read_at: Mapped[datetime | None] = mapped_column(DateTime)


class ImportBatch(OwnedRecord, Base):
    __tablename__ = "import_batches"
    __table_args__ = (UniqueConstraint("user_id", "digest", name="uq_import_batch_user_digest"),)

    digest: Mapped[str] = mapped_column(String(64))
    imported_count: Mapped[int | None] = mapped_column(Integer)
    skipped_count: Mapped[int | None] = mapped_column(Integer)
