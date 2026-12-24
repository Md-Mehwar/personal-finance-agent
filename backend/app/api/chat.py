from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.ai.provider import AIUnavailable, InvalidAIResponse, interpret_spending_question
from app.agent.memory import provider_request
from app.agent.privacy import redact
from app.api.deps import get_current_user, require_csrf
from app.core.config import get_settings
from app.core.database import get_db
from app.models.user import User
from app.schemas.stats import ChatRequest, ChatResponse
from app.services.monthly import get_monthly_spending, ordered_category_totals
from app.services.money import format_rupees
from app.services.rate_limit import limiter

router = APIRouter(tags=["spending assistant"])


@router.post("/chat", response_model=ChatResponse)
def ask_spending(
    payload: ChatRequest,
    user: User = Depends(get_current_user),
    _csrf: str = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> ChatResponse:
    limiter.check(f"ai:{user.id}", 20, 60)
    settings = get_settings()
    try:
        with provider_request(db, user.id, settings):
            message = redact(payload.message, settings)
            context = redact(payload.context, settings) if payload.context else None
            intent = interpret_spending_question(message, context, settings)
    except AIUnavailable as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": "ai_unavailable", "message": exc.message}) from exc
    except InvalidAIResponse as exc:
        raise HTTPException(
            status_code=503,
            detail={"code": "ai_invalid_response", "message": "I couldn't interpret that question. Try naming a month and category."},
        ) from exc

    if intent == "month":
        return ChatResponse(answer="Which single month would you like me to check?", clarification_needed=True)
    if intent == "question":
        return ChatResponse(answer="Would you like a spending total, an expense count, or a breakdown by category?", clarification_needed=True)

    stats = get_monthly_spending(db, user.id, intent.month)
    label = date.fromisoformat(f"{intent.month}-01").strftime("%B %Y")
    categories = ordered_category_totals(stats.category_totals)
    total = format_rupees(stats.total_paise)
    count_label = "expense" if stats.expense_count == 1 else "expenses"
    if intent.category:
        amount = format_rupees(categories.get(intent.category, 0))
        answer = f"In {label}, you spent {amount} on {intent.category}."
    elif intent.view == "top" and categories:
        category, amount = max(categories.items(), key=lambda entry: entry[1])
        answer = f"In {label}, your highest spending category was {category} at {format_rupees(amount)}."
    elif intent.view == "count":
        answer = f"You recorded {stats.expense_count} {count_label} in {label}."
    elif not stats.expense_count:
        answer = f"You recorded no expenses in {label}. Total spending was {total}."
    else:
        answer = f"In {label}, you spent {total} across {stats.expense_count} {count_label}."
        if intent.view == "breakdown":
            parts = ", ".join(f"{name} {format_rupees(value)}" for name, value in categories.items())
            answer += f" Breakdown by category includes {parts}."
    return ChatResponse(answer=answer, month=intent.month)
