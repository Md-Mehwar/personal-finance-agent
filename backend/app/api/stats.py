from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.models.user import User
from app.schemas.stats import MonthlyStats
from app.services.monthly import get_monthly_spending

router = APIRouter(prefix="/stats", tags=["spending"])


@router.get("/monthly", response_model=MonthlyStats)
def monthly_stats(
    month: str | None = Query(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MonthlyStats:
    if month is None:
        current = datetime.now(ZoneInfo(get_settings().app_timezone))
        month = f"{current.year:04d}-{current.month:02d}"
    try:
        return get_monthly_spending(db, user.id, month)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": "invalid_month", "message": "Month must use YYYY-MM format."},
        ) from exc
