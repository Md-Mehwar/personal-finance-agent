from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, ForeignKeyConstraint, Index, JSON, String, Text, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.security import utc_now
from app.models.ledger import OwnedRecord


class Conversation(OwnedRecord, Base):
    __tablename__ = "agent_conversations"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_agent_conversation_owner"),
        Index("ix_agent_conversation_user_updated", "user_id", "updated_at"),
    )

    title: Mapped[str] = mapped_column(String(100))
    run_id: Mapped[str | None] = mapped_column(String(36))
    cancelled_run_id: Mapped[str | None] = mapped_column(String(36))
    run_until: Mapped[datetime | None] = mapped_column(DateTime)
    run_activity: Mapped[list] = mapped_column(JSON, default=list)


class Message(Base):
    __tablename__ = "agent_messages"
    __table_args__ = (Index("ix_agent_message_conversation_id", "conversation_id", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("agent_conversations.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(12))
    text: Mapped[str] = mapped_column(Text)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)


class Approval(OwnedRecord, Base):
    __tablename__ = "agent_approvals"
    __table_args__ = (
        ForeignKeyConstraint(
            ["conversation_id", "user_id"],
            ["agent_conversations.id", "agent_conversations.user_id"],
            ondelete="CASCADE",
        ),
        Index("ix_agent_approval_conversation", "conversation_id", "user_id"),
    )

    conversation_id: Mapped[str] = mapped_column(String(36))
    status: Mapped[str] = mapped_column(String(16), default="pending")
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    actions: Mapped[list] = mapped_column(JSON)
    preview: Mapped[list] = mapped_column(JSON)
    snapshots: Mapped[list] = mapped_column(JSON)
    result: Mapped[dict | None] = mapped_column(JSON, default=None)


class AgentPreference(Base):
    __tablename__ = "agent_preferences"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    enabled: Mapped[bool] = mapped_column(default=False)
    external_consent: Mapped[bool] = mapped_column(default=False, server_default=false())
    timezone: Mapped[str] = mapped_column(String(64))
    priority: Mapped[str] = mapped_column(String(16), default="balanced")


class AgentSlot(Base):
    __tablename__ = "agent_slots"

    slot: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    lease: Mapped[str] = mapped_column(String(36))
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class AgentUsage(Base):
    __tablename__ = "agent_usage"

    scope: Mapped[str] = mapped_column(String(45), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    calls: Mapped[int] = mapped_column(default=0)
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
