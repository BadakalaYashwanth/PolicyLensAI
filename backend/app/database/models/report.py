"""Report model (Step 10: real PDF generation, versioning)."""

from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, GUID, new_uuid, utcnow

REPORT_STATUSES = ("pending", "generating", "ready", "failed")
REPORT_TYPES = ("full", "executive")


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("documents.id"), nullable=False, index=True
    )
    analysis_id: Mapped[str | None] = mapped_column(
        GUID, ForeignKey("analyses.id"), nullable=True, index=True
    )
    owner_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("users.id"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(
        Enum(*REPORT_STATUSES, name="report_status"), nullable=False, default="pending"
    )
    language: Mapped[str] = mapped_column(String(10), nullable=False, default="en")
    # Step 14: how the localized text was produced + original policy language.
    translation_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="source", server_default="source"
    )
    original_language: Mapped[str] = mapped_column(
        String(10), nullable=False, default="en", server_default="en"
    )
    # Step 10: full report vs executive summary; version per (analysis, type)
    report_type: Mapped[str] = mapped_column(String(20), nullable=False, default="full")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    storage_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
