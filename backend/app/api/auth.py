from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_csrf
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import hash_password, hash_token, new_token, session_expiration, utc_now, verify_password
from app.models.session import AuthSession
from app.models.user import User
from app.schemas.auth import CSRFRead, LoginRequest, RegisterRequest, UserRead
from app.services.rate_limit import check_auth

router = APIRouter(prefix="/auth", tags=["authentication"])
_DUMMY_PASSWORD_HASH = hash_password(new_token())


def _set_csrf_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        settings.csrf_cookie_name,
        token,
        max_age=settings.session_hours * 3600,
        secure=settings.cookie_secure,
        httponly=True,
        samesite="strict",
        path="/",
    )


def _issue_session(request: Request, response: Response, user: User, db: Session) -> None:
    settings = get_settings()
    previous_token = request.cookies.get(settings.session_cookie_name)
    if previous_token:
        db.execute(delete(AuthSession).where(AuthSession.token_hash == hash_token(previous_token)))
    raw_session = new_token()
    csrf_token = new_token()
    created_at = utc_now()
    db.add(
        AuthSession(
            user_id=user.id,
            token_hash=hash_token(raw_session),
            csrf_hash=hash_token(csrf_token),
            created_at=created_at,
            expires_at=session_expiration(created_at),
        )
    )
    db.commit()
    response.set_cookie(
        settings.session_cookie_name,
        raw_session,
        max_age=settings.session_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )
    _set_csrf_cookie(response, csrf_token)
    response.headers["X-CSRF-Token"] = csrf_token


@router.get("/csrf", response_model=CSRFRead)
def csrf_token(request: Request, response: Response, db: Session = Depends(get_db)) -> CSRFRead:
    settings = get_settings()
    token = request.cookies.get(settings.csrf_cookie_name)
    session_value = request.cookies.get(settings.session_cookie_name)
    auth_session = None
    if session_value:
        auth_session = db.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(session_value)))
        if auth_session and auth_session.expires_at <= utc_now():
            db.delete(auth_session)
            db.commit()
            auth_session = None
    if not token or (auth_session and auth_session.csrf_hash != hash_token(token)):
        token = new_token()
        _set_csrf_cookie(response, token)
        if auth_session:
            auth_session.csrf_hash = hash_token(token)
            db.commit()
    return CSRFRead(
        csrf_token=token, timezone=settings.app_timezone, portfolio_demo=settings.production,
        simulated_ai=settings.ai_enabled and settings.ai_provider == "mock",
    )


@router.post("/register", response_model=UserRead, status_code=201)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    _csrf: str = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> User:
    if get_settings().production and not payload.demo_confirmed:
        raise HTTPException(422, detail={
            "code": "confirmation_required", "message": "Confirm that you are an adult using sample data only.",
        })
    check_auth(db, request, "register", payload.email)
    if db.scalar(select(User.id).where(User.email == payload.email)):
        raise HTTPException(status_code=409, detail={"code": "email_exists", "message": "An account with this email already exists."})
    user = User(name=payload.name, email=payload.email, password_hash=hash_password(payload.password), created_at=utc_now())
    db.add(user)
    try:
        db.flush()
        _issue_session(request, response, user, db)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail={"code": "email_exists", "message": "An account with this email already exists."}) from exc
    return user


@router.post("/login", response_model=UserRead)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    _csrf: str = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> User:
    check_auth(db, request, "login", payload.email)
    user = db.scalar(select(User).where(User.email == payload.email))
    verified = verify_password(payload.password, user.password_hash if user else _DUMMY_PASSWORD_HASH)
    if not verified or not user:
        raise HTTPException(status_code=401, detail={"code": "invalid_credentials", "message": "Email or password is incorrect."})
    # Serialize session creation with password changes before committing a new session.
    unchanged = db.execute(update(User).where(User.id == user.id, User.password_hash == user.password_hash)
                           .values(password_hash=User.password_hash))
    if unchanged.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=401, detail={"code": "invalid_credentials", "message": "Email or password is incorrect."})
    _issue_session(request, response, user, db)
    return user


@router.post("/logout", status_code=200)
def logout(
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    _csrf: str = Depends(require_csrf),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    settings = get_settings()
    raw_session = request.cookies.get(settings.session_cookie_name)
    if raw_session:
        session = db.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(raw_session), AuthSession.user_id == user.id))
        if session:
            db.delete(session)
            db.commit()
    clear_cookies(response)
    return {"message": "Signed out."}


def clear_cookies(response: Response) -> None:
    settings = get_settings()
    for name in (settings.session_cookie_name, settings.csrf_cookie_name):
        response.delete_cookie(name, path="/", secure=settings.cookie_secure, httponly=True, samesite="strict")


@router.get("/me", response_model=UserRead)
def me(user: User = Depends(get_current_user)) -> User:
    return user
