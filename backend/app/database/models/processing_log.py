"""ProcessingLog — observable pipeline stage record (Step 4 §14).

Messages are safe operational text only — never document content.
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, GUID, new_uuid, utcnow

PIPELINE_STAGES = (
    "queued",
    "validating",
    "extracting_text",
    "performing_ocr",
    "cleaning_text",
    "detecting_sections",
    "segmenting_clauses",
    "extracting_fields",
    "saving_results",
    "completed",
    "failed",
    "review_required",
)


class ProcessingLog(Base):
    __tablename__ = "processing_logs"
    __table_args__ = (Index("ix_processing_logs_doc_created", "document_id", "created_at"),)

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("documents.id"), nullable=False, index=True
    )
    analysis_id: Mapped[str | None] = mapped_column(
        GUID, ForeignKey("analyses.id"), nullable=True, index=True
    )
    job_id: Mapped[str | None] = mapped_column(
        GUID, ForeignKey("analysis_jobs.id"), nullable=True
    )
    stage: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="info")
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
