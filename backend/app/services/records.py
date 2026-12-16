from hashlib import sha256
from typing import TypeVar

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.finance_deps import reject
from app.models.ledger import OwnedRecord

Record = TypeVar("Record", bound=OwnedRecord)


def owned(db: Session, model: type[Record], user_id: str, record_id: str) -> Record:
    row = db.scalar(select(model).where(model.id == record_id, model.user_id == user_id))
    if row is None:
        reject(404, "not_found", "This record was not found.")
    return row


def create_once(db: Session, model, user_id: str, key: str, payload: BaseModel, **fields):
    digest = sha256(payload.model_dump_json().encode()).hexdigest()
    match = select(model).where(model.user_id == user_id, model.idempotency_key == key)
    existing = db.scalar(match)
    if existing is None:
        row = model(user_id=user_id, idempotency_key=key, request_hash=digest, **fields)
        db.add(row)
        try:
            db.commit()
            return row
        except IntegrityError:
            db.rollback()
            existing = db.scalar(match)
            if existing is None:
                raise
    if existing.request_hash != digest:
        reject(409, "idempotency_conflict", "This request key already belongs to different data.")
    return existing


def insert_for(db: Session, model):
    from sqlalchemy.dialects.postgresql import insert as postgres_insert
    from sqlalchemy.dialects.sqlite import insert as sqlite_insert

    if db.get_bind().dialect.name == "postgresql":
        return postgres_insert(model)
    return sqlite_insert(model)
