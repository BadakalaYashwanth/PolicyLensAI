"""AnalysisJob model — background-processing unit of work."""

from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, GUID, new_uuid, utcnow

JOB_STATUSES = ("queued", "processing", "completed", "failed", "cancelled")


class AnalysisJob(Base):
    __tablename__ = "analysis_jobs"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    analysis_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("analyses.id"), nullable=False, index=True
    )
    owner_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("users.id"), nullable=False, index=True
    )
    job_status: Mapped[str] = mapped_column(
        Enum(*JOB_STATUSES, name="job_status"), nullable=False, default="queued"
    )
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    analysis: Mapped["Analysis"] = relationship(back_populates="jobs")
