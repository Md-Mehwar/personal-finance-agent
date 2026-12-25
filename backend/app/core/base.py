"""Declarative metadata can be imported without opening or configuring an application database."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
