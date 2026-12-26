"""Declarative base + shared column helpers."""

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.types import CHAR, JSON, TypeDecorator
from sqlalchemy.dialects.postgresql import JSONB


class Base(DeclarativeBase):
    pass


class GUID(TypeDecorator):
    """UUID stored as CHAR(36) on SQLite and native UUID on PostgreSQL."""

    impl = CHAR(36)
    cache_ok = True

    def process_bind_param(self, value, _dialect):
        return str(value) if value is not None else None

    def process_result_value(self, value, _dialect):
        return value


def new_uuid() -> str:
    return str(uuid4())


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# JSON column that is JSONB on PostgreSQL and plain JSON elsewhere (SQLite dev).
JSONVariant = JSON().with_variant(JSONB, "postgresql")
