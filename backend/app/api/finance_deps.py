from datetime import date, datetime
from typing import Annotated, NoReturn
from zoneinfo import ZoneInfo

from fastapi import Depends, Header, HTTPException

from app.api.deps import get_current_user, require_csrf
from app.core.config import get_settings
from app.core.database import get_db
from app.models.user import User
from sqlalchemy.orm import Session

Account = Annotated[User, Depends(get_current_user)]
Store = Annotated[Session, Depends(get_db)]
CSRF = Annotated[str, Depends(require_csrf)]
RequestKey = Annotated[str, Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9._:-]{8,80}$")]


def reject(status: int, code: str, message: str) -> NoReturn:
    raise HTTPException(status_code=status, detail={"code": code, "message": message})


def today() -> date:
    return datetime.now(ZoneInfo(get_settings().app_timezone)).date()
