from collections import defaultdict, deque
from threading import Lock
from time import monotonic

from fastapi import HTTPException, Request


class InMemoryRateLimiter:
    """Small single-process limiter; use a shared store when deploying multiple workers."""

    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check(self, key: str, limit: int, window_seconds: int) -> None:
        now = monotonic()
        with self._lock:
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
