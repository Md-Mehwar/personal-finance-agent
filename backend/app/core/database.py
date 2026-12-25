from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


def enable_sqlite_foreign_keys(connection, _record) -> None:
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def _make_engine(url: str, *, serverless: bool = False):
    kwargs: dict[str, object] = {"pool_pre_ping": True, "hide_parameters": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    if url.startswith("postgresql+psycopg"):
        # A warm function may reuse one connection. Neon pools across instances.
        kwargs.update(pool_size=1 if serverless else 3, max_overflow=1, pool_timeout=5,
                      pool_recycle=120 if serverless else 300,
                      connect_args={"connect_timeout": 8, "prepare_threshold": None})
    database_engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):
        event.listen(database_engine, "connect", enable_sqlite_foreign_keys)
    return database_engine


settings = get_settings()
engine = _make_engine(settings.database_url, serverless=settings.serverless)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
