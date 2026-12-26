"""Shared schema helpers."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


def iso_or_none(value: datetime | None) -> str | None:
    return value.isoformat() if value else None
