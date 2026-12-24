from collections import defaultdict, deque
from datetime import timedelta
from threading import Lock
from time import monotonic

from fastapi import HTTPException, Request
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_token, utc_now
from app.models.account_tools import AuthLimit
from app.services.records import insert_for


class InMemoryRateLimiter:
    """Small single-process limiter; use a shared store when deploying multiple workers."""

    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, limit: int, window_seconds: int) -> None:
        now = monotonic()
        with self._lock:
            if len(self._events) >= 4096 and key not in self._events:
                for stale in [name for name, hits in self._events.items() if not hits or hits[-1] <= now - 60]:
                    del self._events[stale]
                if len(self._events) >= 4096:
                    raise HTTPException(429, detail={"code": "rate_limited", "message": "Please try again shortly."})
            events = self._events[key]
            while events and events[0] <= now - window_seconds:
                events.popleft()
            if len(events) >= limit:
                raise HTTPException(
                    status_code=429,
                    detail={"code": "rate_limited", "message": "Too many requests. Please try again shortly."},
                    headers={"Retry-After": str(window_seconds)},
                )
            events.append(now)

    def clear(self) -> None:
        with self._lock:
            self._events.clear()


limiter = InMemoryRateLimiter()


def client_key(request: Request, group: str) -> str:
    # Never trust forwarded IP headers unless a trusted proxy is configured.
    host = request.client.host if request.client else "unknown"
    return f"{group}:{host}"


def check_auth(db: Session, request: Request, action: str, email: str) -> None:
    """Charge attempts before expensive password hashing, including failed logins."""
    ip = client_key(request, action)
    if not get_settings().production:
        limiter.check(ip, 5 if action == "register" else 10, 60)
        return
    now = utc_now()
    minute = now.replace(second=0, microsecond=0) + timedelta(minutes=1)
    hour = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    limits = [(ip, minute, 10), (f"{action}:email:{email}", hour, 12)]
    if action == "register":
        tomorrow = now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
        limits = [(ip, hour, 4), ("register:global", tomorrow, 50)]
    db.execute(delete(AuthLimit).where(AuthLimit.expires_at <= now))
    for key, expiry, limit in limits:
        bucket = hash_token(f"{key}:{expiry.isoformat()}")
        initial = insert_for(db, AuthLimit).values(bucket=bucket, expires_at=expiry, attempts=1)
        result = db.execute(initial.on_conflict_do_update(
            index_elements=[AuthLimit.bucket],
            set_={"attempts": AuthLimit.attempts + 1},
            where=AuthLimit.attempts < limit,
        ).returning(AuthLimit.attempts))
        if result.scalar_one_or_none() is None:
            db.rollback()
            raise HTTPException(429, detail={
                "code": "rate_limited", "message": "Too many attempts. Please try again later.",
            }, headers={"Retry-After": str(int((expiry - now).total_seconds()) + 1)})
    db.commit()
