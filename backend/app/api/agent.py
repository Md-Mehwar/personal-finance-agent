from datetime import datetime
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query, Response
from sqlalchemy import delete, select, update

from app.agent import approvals, memory, orchestrator
from app.agent.privacy import redact
from app.agent.schemas import (
    ApprovalView, CancelInput, ConversationDetail, ConversationInput, ConversationView,
    Decision, MessageInput, PreferenceInput, TurnResult,
)
from app.agent.tools import ToolContext
from app.api.finance_deps import Account, CSRF, Store, reject
from app.core.config import get_settings
from app.core.security import utc_now
from app.models.agent import AgentPreference, Approval, Conversation, Message
from app.services.rate_limit import limiter
from app.services.records import insert_for

router = APIRouter(prefix="/agent", tags=["financial assistant"])


@router.get("/preferences")
def read_preferences(user: Account, db: Store):
    settings = get_settings()
    return memory.preferences(db, user.id, settings) | {
        "available": settings.ai_enabled and settings.ai_configured and settings.ai_provider in {"gemini", "mock"},
        "external_provider": settings.ai_provider != "mock",
        "simulated": settings.ai_provider == "mock",
    }


@router.put("/preferences")
def set_preferences(payload: PreferenceInput, user: Account, db: Store, _csrf: CSRF):
    settings = get_settings()
    if payload.enabled and settings.ai_provider != "mock" and not payload.external_consent:
        reject(422, "consent_required", "Confirm the external AI data policy before enabling AI.")
    data = payload.model_dump()
    data["external_consent"] = payload.enabled and payload.external_consent and settings.ai_provider != "mock"
    insert = insert_for(db, AgentPreference).values(user_id=user.id, **data)
    db.execute(insert.on_conflict_do_update(index_elements=[AgentPreference.user_id], set_=data))
    db.commit()
    return read_preferences(user, db)


@router.delete("/preferences")
def reset_preferences(user: Account, db: Store, _csrf: CSRF):
    db.execute(delete(AgentPreference).where(AgentPreference.user_id == user.id))
    db.commit()
    return read_preferences(user, db)


@router.get("/conversations", response_model=list[ConversationView])
def list_conversations(user: Account, db: Store, offset: int = Query(default=0, ge=0, le=10_000)):
    return db.scalars(select(Conversation).where(Conversation.user_id == user.id)
                      .order_by(Conversation.updated_at.desc(), Conversation.id).offset(offset).limit(50)).all()


@router.post("/conversations", status_code=201, response_model=ConversationView)
def create_conversation(payload: ConversationInput, user: Account, db: Store, _csrf: CSRF):
    limiter.check(f"agent-conversation:{user.id}", 20, 60)
    row = Conversation(user_id=user.id, title=redact(payload.title, get_settings()))
    db.add(row)
    db.commit()
    return row


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def read_conversation(conversation_id: str, user: Account, db: Store, before: int | None = Query(default=None, ge=1)):
    row = memory.owned_conversation(db, user.id, conversation_id)
    statement = select(Message).where(Message.conversation_id == row.id)
    if before is not None:
        statement = statement.where(Message.id < before)
    pages = db.scalars(statement.order_by(Message.id.desc()).limit(41)).all()
    ids = {entry.details.get("approval_id") for entry in pages[:40]} - {None}
    decisions = db.scalars(select(Approval).where(Approval.conversation_id == row.id,
                           Approval.user_id == user.id, Approval.id.in_(ids))).all()
    active = bool(row.run_id and row.run_until and row.run_until > utc_now())
    return ConversationDetail(
        id=row.id, title=row.title, updated_at=row.updated_at, messages=list(reversed(pages[:40])),
        approvals=[approvals.view(decision) for decision in decisions], active=active,
        activity=row.run_activity if active else [], older_messages=len(pages) > 40,
    )


@router.patch("/conversations/{conversation_id}", response_model=ConversationView)
def rename_conversation(conversation_id: str, payload: ConversationInput, user: Account, db: Store, _csrf: CSRF):
    row = memory.owned_conversation(db, user.id, conversation_id)
    row.title = redact(payload.title, get_settings())
    db.commit()
    return row


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: str, user: Account, db: Store, _csrf: CSRF):
    db.delete(memory.owned_conversation(db, user.id, conversation_id))
    db.commit()
    return Response(status_code=204)


@router.post("/conversations/{conversation_id}/messages", response_model=TurnResult)
def ask_agent(conversation_id: str, payload: MessageInput, user: Account, db: Store, _csrf: CSRF):
    settings = get_settings()
    prefs = memory.require_ai(db, user.id, settings)
    limiter.check(f"agent-chat:{user.id}", 12, 60)
    conversation = memory.owned_conversation(db, user.id, conversation_id)
    run_id = str(payload.run_id or uuid4())
    with memory.execution(db, settings):
        memory.acquire(db, user.id, conversation.id, run_id, settings)
        reference = datetime.now(ZoneInfo(prefs["timezone"])).date()
        context = ToolContext(db, user.id, reference, settings, prefs["priority"])
        message, approval = orchestrator.respond(context, conversation.id, run_id, payload.text)
        return {"message": message, "approval": approvals.view(approval) if approval else None}


@router.post("/conversations/{conversation_id}/cancel", status_code=204)
def cancel_request(conversation_id: str, payload: CancelInput, user: Account, db: Store, _csrf: CSRF):
    memory.owned_conversation(db, user.id, conversation_id)
    run_id = str(payload.run_id)
    db.execute(update(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user.id)
               .values(cancelled_run_id=run_id))
    if memory.release(db, user.id, conversation_id, run_id):
        db.add(Message(conversation_id=conversation_id, role="event", text="Request cancelled.",
                       details={"status": "cancelled"}))
    db.commit()
    return Response(status_code=204)


@router.post("/approvals/{approval_id}/decision", response_model=ApprovalView)
def decide(approval_id: str, payload: Decision, user: Account, db: Store, _csrf: CSRF):
    prefs = memory.preferences(db, user.id, get_settings())
    return approvals.decide(db, user, approval_id, payload, datetime.now(ZoneInfo(prefs["timezone"])).date())


@router.get("/activity")
def activity(user: Account, db: Store, offset: int = Query(default=0, ge=0, le=10_000)):
    rows = db.execute(select(Message, Conversation.title)
                      .join(Conversation, Conversation.id == Message.conversation_id)
                      .where(Conversation.user_id == user.id, Message.role.in_(["assistant", "event"]))
                      .order_by(Message.id.desc()).offset(offset).limit(50)).all()
    return [{
        "id": message.id, "conversation_id": message.conversation_id, "title": title,
        "timestamp": message.created_at, "status": message.details.get("status", "completed"),
        "events": message.details.get("events", []), "approval_id": message.details.get("approval_id"),
    } for message, title in rows]
