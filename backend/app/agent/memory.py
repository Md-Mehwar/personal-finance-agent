from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.agent.privacy import redact
from app.api.finance_deps import reject
from app.core.config import Settings
from app.core.security import utc_now
from app.models.agent import AgentPreference, AgentSlot, AgentUsage, Conversation, Message
from app.services.records import insert_for


def preferences(db: Session, user_id: str, settings: Settings) -> dict:
    row = db.get(AgentPreference, user_id)
    if row:
        enabled = row.enabled and (settings.ai_provider == "mock" or row.external_consent)
        return {"enabled": enabled, "timezone": row.timezone, "priority": row.priority}
    return {"enabled": settings.ai_provider == "mock", "timezone": settings.app_timezone, "priority": "balanced"}


def owned_conversation(db: Session, user_id: str, conversation_id: str) -> Conversation:
    conversation = db.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user_id))
    if conversation is None:
        reject(404, "not_found", "This conversation was not found.")
    return conversation


def recent_context(db: Session, conversation_id: str, settings: Settings) -> dict:
    rows = db.scalars(select(Message).where(Message.conversation_id == conversation_id, Message.role.in_(["user", "assistant"]))
                      .order_by(Message.id.desc()).limit(settings.agent_context_messages)).all()
    ordered = list(reversed(rows))
    return {
        "recent_questions": [redact(row.text, settings)[:500] for row in ordered if row.role == "user"],
        "recent_periods": list(dict.fromkeys(
            period for row in ordered if row.role == "assistant" for period in row.details.get("periods", [])
        ))[-6:],
    }


def require_ai(db: Session, user_id: str, settings: Settings) -> dict:
    if not settings.ai_enabled:
        reject(503, "ai_disabled", "AI features are disabled. You can still manage your finances manually.")
    if not settings.ai_configured:
        reject(503, "ai_unavailable", "AI is unavailable. You can still manage your finances manually.")
    prefs = preferences(db, user_id, settings)
    if not prefs["enabled"]:
        reject(403, "agent_disabled", "Enable AI in Financial Assistant settings before using this feature.")
    return prefs


@contextmanager
def execution(db: Session, settings: Settings) -> Iterator[None]:
    """A crashed process releases its slot by expiry. A late worker cannot release a newer lease."""
    lease = str(uuid4())
    now = utc_now()
    expires = now + timedelta(seconds=settings.agent_timeout_seconds + 15)
    for slot in range(settings.agent_max_concurrent):
        insert = insert_for(db, AgentSlot).values(slot=slot, lease=lease, expires_at=expires)
        result = db.execute(insert.on_conflict_do_update(
            index_elements=[AgentSlot.slot], set_={"lease": lease, "expires_at": expires},
            where=AgentSlot.expires_at <= now,
        ).returning(AgentSlot.slot))
        if result.scalar_one_or_none() is not None:
            db.commit()
            break
    else:
        db.rollback()
        reject(429, "agent_busy", "The assistant is busy. Please try again in a moment.")
    try:
        yield
    finally:
        db.rollback()
        db.execute(delete(AgentSlot).where(AgentSlot.slot == slot, AgentSlot.lease == lease))
        db.commit()


@contextmanager
def provider_request(db: Session, user_id: str, settings: Settings) -> Iterator[None]:
    require_ai(db, user_id, settings)
    if settings.ai_provider == "mock":
        yield
        return
    with execution(db, settings):
        reserve(db, user_id, settings)
        yield


def reserve(db: Session, user_id: str, settings: Settings) -> None:
    require_ai(db, user_id, settings)
    day = utc_now().date()
    for scope, limit in (("global", settings.agent_global_daily_calls), ("user:" + user_id, settings.agent_user_daily_calls)):
        initial = insert_for(db, AgentUsage).values(scope=scope, day=day, calls=0, input_tokens=0, output_tokens=0)
        db.execute(initial.on_conflict_do_nothing())
        changed = db.execute(update(AgentUsage).where(
            AgentUsage.scope == scope, AgentUsage.day == day, AgentUsage.calls < limit,
        ).values(calls=AgentUsage.calls + 1))
        if changed.rowcount != 1:
            db.rollback()
            reject(429, "agent_daily_limit", "The assistant’s daily request limit has been reached. Try again after midnight UTC.")
    db.commit()


def record_usage(db: Session, user_id: str, input_tokens: int, output_tokens: int) -> None:
    if not input_tokens and not output_tokens:
        return
    db.execute(update(AgentUsage).where(
        AgentUsage.scope.in_(["global", "user:" + user_id]), AgentUsage.day == utc_now().date(),
    ).values(input_tokens=AgentUsage.input_tokens + input_tokens, output_tokens=AgentUsage.output_tokens + output_tokens))
    db.commit()


def acquire(db: Session, owner: str, conversation_id: str, run_id: str, settings: Settings) -> None:
    now = utc_now()
    conditions = (
        Conversation.id == conversation_id, Conversation.user_id == owner,
        (Conversation.run_id.is_(None) | (Conversation.run_until <= now)),
        (Conversation.cancelled_run_id.is_(None) | (Conversation.cancelled_run_id != run_id)),
    )
    changed = db.execute(update(Conversation).where(*conditions).values(
        run_id=run_id, run_until=now + timedelta(seconds=settings.agent_timeout_seconds + 10), run_activity=[],
    ))
    if changed.rowcount != 1:
        db.rollback()
        cancelled = db.scalar(select(Conversation.cancelled_run_id).where(
            Conversation.id == conversation_id, Conversation.user_id == owner,
        ))
        if cancelled == run_id:
            reject(409, "agent_cancelled", "The request was cancelled.")
        reject(409, "agent_busy", "A request is already running in this conversation.")
    db.commit()


def running(db: Session, user_id: str, conversation_id: str, run_id: str) -> bool:
    current = db.scalar(select(Conversation.run_id).where(Conversation.id == conversation_id, Conversation.user_id == user_id))
    return current == run_id


def release(db: Session, owner: str, conversation_id: str, run_id: str) -> bool:
    changed = db.execute(update(Conversation).where(
        Conversation.id == conversation_id, Conversation.user_id == owner, Conversation.run_id == run_id,
    ).values(run_id=None, run_until=None, run_activity=[], updated_at=utc_now()))
    return changed.rowcount == 1
