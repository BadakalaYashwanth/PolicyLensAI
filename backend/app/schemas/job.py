"""Analysis job schemas."""

from datetime import datetime

from app.schemas.common import ORMModel


class JobPublic(ORMModel):
    id: str
    analysis_id: str
    job_status: str
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
