import hashlib
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.provider import AIUnavailable, InvalidAIResponse, suggest_category
from app.agent.memory import reserve
from app.api.deps import get_current_user, require_csrf
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import utc_now
from app.models.expense import Expense
from app.models.user import User
from app.schemas.common import CATEGORIES
from app.schemas.ai import CategorySuggestion, CategorySuggestionRequest
from app.schemas.expense import ExpenseCreate, ExpenseList, ExpenseRead
from app.services.money import rupees_to_paise
from app.services.rate_limit import limiter

router = APIRouter(prefix="/expenses", tags=["expenses"])


@router.post("", response_model=ExpenseRead, status_code=201)
def create_expense(
    payload: ExpenseCreate,
    user: User = Depends(get_current_user),
    _csrf: str = Depends(require_csrf),
    db: Session = Depends(get_db),
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=80),
) -> Expense:
    if not re.fullmatch(r"[A-Za-z0-9._:-]{8,80}", idempotency_key):
        raise HTTPException(status_code=422, detail={"code": "invalid_idempotency_key", "message": "Idempotency-Key has an invalid format."})
    if payload.expense_date > datetime.now(ZoneInfo(get_settings().app_timezone)).date():
        # Future expenses are rejected using local wall date, avoiding silent calendar surprises.
        raise HTTPException(status_code=422, detail={"code": "invalid_date", "message": "Expense date cannot be in the future."})
    body_hash = hashlib.sha256(payload.model_dump_json().encode()).hexdigest()
    prior = db.scalar(
        select(Expense).where(Expense.user_id == user.id, Expense.idempotency_key == idempotency_key)
    )
    if prior:
        if prior.request_hash != body_hash:
            raise HTTPException(status_code=409, detail={"code": "idempotency_conflict", "message": "This request key was already used for a different expense."})
        return prior
    expense = Expense(
        user_id=user.id,
        description=payload.description,
        amount_paise=rupees_to_paise(payload.amount),
        expense_date=payload.expense_date,
        category=payload.category.value,
        idempotency_key=idempotency_key,
        request_hash=body_hash,
        created_at=utc_now(),
    )
    db.add(expense)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        prior = db.scalar(
            select(Expense).where(Expense.user_id == user.id, Expense.idempotency_key == idempotency_key)
        )
        if not prior:
            raise
        if prior.request_hash == body_hash:
            return prior
        raise HTTPException(status_code=409, detail={"code": "idempotency_conflict", "message": "This request key was already used."}) from exc
    db.refresh(expense)
    return expense


@router.get("", response_model=ExpenseList)
def list_expenses(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ExpenseList:
    items = db.scalars(
        select(Expense)
        .where(Expense.user_id == user.id)
        .order_by(Expense.expense_date.desc(), Expense.created_at.desc())
        .limit(100)
    ).all()
    return ExpenseList(items=list(items))


@router.post("/suggest-category", response_model=CategorySuggestion)
def category_suggestion(
    payload: CategorySuggestionRequest,
    user: User = Depends(get_current_user),
    _csrf: str = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    limiter.check(f"ai:{user.id}", 20, 60)
    settings = get_settings()
    if not settings.ai_enabled:
        raise HTTPException(503, detail={"code": "ai_disabled", "message": "AI features are disabled."})
    if settings.ai_provider == "gemini":
        reserve(db, user.id, settings)
    try:
        category = suggest_category(payload.description, settings)
    except AIUnavailable as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": "ai_unavailable", "message": exc.message}) from exc
    except InvalidAIResponse as exc:
        raise HTTPException(status_code=503, detail={"code": "ai_invalid_response", "message": "AI returned an unsupported category. You can choose a category manually."}) from exc
    if category not in CATEGORIES:
        raise HTTPException(status_code=503, detail={"code": "ai_invalid_response", "message": "AI returned an unsupported category. You can choose a category manually."})
    return {"category": category}
