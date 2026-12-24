from fastapi import APIRouter, Request, Response
from sqlalchemy import delete, update

from app.api.auth import clear_cookies
from app.api.finance_deps import Account, CSRF, Store, reject, today
from app.core.config import get_settings
from app.core.security import hash_password, hash_token, utc_now, verify_password
from app.models.account_tools import Notification, UserPreference
from app.models.agent import AgentUsage
from app.models.session import AuthSession
from app.models.user import User
from app.schemas.account_tools import AccountSettings, DeleteAccount, NotificationList, PasswordInput, Preferences, ProfileInput, SampleInput
from app.schemas.auth import UserRead
from app.services.notifications import materialize_notifications, preferences_for
from app.services import sample
from app.services.rate_limit import limiter
from app.services.records import insert_for, owned

router = APIRouter(tags=["settings and notifications"])


@router.get("/settings", response_model=AccountSettings)
def settings(user: Account, db: Store):
    return AccountSettings(profile=UserRead.model_validate(user), preferences=preferences_for(db, user.id),
                           timezone=get_settings().app_timezone, sample_available=sample.available(db, user.id))


@router.post("/settings/sample", status_code=204)
def load_sample(payload: SampleInput, user: Account, db: Store, _csrf: CSRF):
    sample.populate(db, user.id, today())
    return Response(status_code=204)


@router.delete("/settings/account", status_code=204)
def delete_account(payload: DeleteAccount, user: Account, db: Store, _csrf: CSRF):
    limiter.check(f"password:{user.id}", 5, 60)
    if not verify_password(payload.password, user.password_hash):
        reject(403, "incorrect_password", "The current password is incorrect.")
    result = db.execute(delete(User).where(User.id == user.id, User.password_hash == user.password_hash))
    if result.rowcount != 1:
        reject(409, "password_changed", "The password changed. Sign in again.")
    db.execute(delete(AgentUsage).where(AgentUsage.scope == "user:" + user.id))
    db.commit()
    response = Response(status_code=204)
    clear_cookies(response)
    return response


@router.patch("/settings/profile", response_model=UserRead)
def update_profile(payload: ProfileInput, user: Account, db: Store, _csrf: CSRF):
    user.name = " ".join(payload.name.split())
    db.commit()
    return user


@router.put("/settings/preferences", response_model=Preferences)
def update_preferences(payload: Preferences, user: Account, db: Store, _csrf: CSRF):
    fields = payload.model_dump()
    stmt = insert_for(db, UserPreference).values(user_id=user.id, **fields)
    db.execute(stmt.on_conflict_do_update(index_elements=["user_id"], set_={**fields, "updated_at": utc_now()}))
    db.commit()
    return payload


@router.post("/settings/password", status_code=204)
def update_password(payload: PasswordInput, user: Account, db: Store, _csrf: CSRF, request: Request):
    limiter.check(f"password:{user.id}", 5, 60)
    original = user.password_hash
    if not verify_password(payload.current_password, original):
        reject(403, "incorrect_password", "The current password is incorrect.")
    if payload.current_password == payload.new_password:
        reject(422, "unchanged_password", "Choose a different password.")
    update_result = db.execute(update(User).where(User.id == user.id, User.password_hash == original)
                               .values(password_hash=hash_password(payload.new_password)))
    if update_result.rowcount != 1:
        db.rollback()
        reject(409, "password_changed", "The password changed. Sign in again.")
    current_token = request.cookies[get_settings().session_cookie_name]
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id, AuthSession.token_hash != hash_token(current_token)))
    db.commit()
    return Response(status_code=204)


@router.get("/notifications", response_model=NotificationList)
def notifications(user: Account, db: Store):
    return materialize_notifications(db, user.id, today())


@router.post("/notifications/read-all", status_code=204)
def read_all(user: Account, db: Store, _csrf: CSRF):
    db.execute(update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None)).values(read_at=utc_now()))
    db.commit()
    return Response(status_code=204)


@router.post("/notifications/{notification_id}/read", status_code=204)
def read_one(notification_id: str, user: Account, db: Store, _csrf: CSRF):
    row = owned(db, Notification, user.id, notification_id)
    if row.read_at is None:
        row.read_at = utc_now()
        db.commit()
    return Response(status_code=204)
