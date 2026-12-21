"""Seed synthetic login fixtures for the browser suite's disposable database."""
import os
from uuid import UUID

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import hash_password, utc_now
from app.models import User


def main():
    if get_settings().app_env != "test" or not os.environ.get("DATABASE_URL"):
        raise SystemExit("Browser fixtures require an explicit test database.")
    run_id = str(UUID(os.environ["PFA_BROWSER_RUN_ID"]))
    password = hash_password("playwright-agent-demo-password")
    with SessionLocal() as db:
        for label in ("batch", "context", "isolation", "cancel"):
            email = f"agent-{label}-{run_id}@example.com"
            if not db.scalar(select(User.id).where(User.email == email)):
                db.add(User(name="Assistant Demo", email=email, password_hash=password, created_at=utc_now()))
        db.commit()


if __name__ == "__main__":
    main()
