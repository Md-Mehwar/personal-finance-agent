import hmac

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import hash_token, utc_now
from app.models.session import AuthSession
from app.models.user import User


def require_csrf(request: Request, db: Session = Depends(get_db)) -> str:
    settings = get_settings()
    cookie_token = request.cookies.get(settings.csrf_cookie_name)
    header_token = request.headers.get("X-CSRF-Token")
    if not cookie_token or not header_token or not hmac.compare_digest(
        cookie_token.encode(), header_token.encode()
    ):
        raise HTTPException(status_code=403, detail={"code": "csrf_failed", "message": "Request verification failed. Refresh and try again."})
    raw_session = request.cookies.get(settings.session_cookie_name)
    if raw_session:
        session = db.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(raw_session)))
        if session and session.expires_at > utc_now() and not hmac.compare_digest(session.csrf_hash, hash_token(cookie_token)):
            raise HTTPException(status_code=403, detail={"code": "csrf_failed", "message": "Request verification failed. Refresh and try again."})
    return cookie_token


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    settings = get_settings()
    raw_session = request.cookies.get(settings.session_cookie_name)
    if not raw_session:
        raise HTTPException(status_code=401, detail={"code": "unauthenticated", "message": "Please sign in to continue."})
    session = db.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(raw_session)))
    if not session:
        raise HTTPException(status_code=401, detail={"code": "unauthenticated", "message": "Please sign in to continue."})
    if session.expires_at <= utc_now():
        db.delete(session)
        db.commit()
        raise HTTPException(status_code=401, detail={"code": "session_expired", "message": "Your session has expired. Please sign in again."})
    user = db.get(User, session.user_id)
    if not user:
        db.delete(session)
        db.commit()
        raise HTTPException(status_code=401, detail={"code": "unauthenticated", "message": "Please sign in to continue."})
    return user
