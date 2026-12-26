"""ExtractedPage — per-page extraction record (Step 4).

Both original and normalized text are retained: original is the evidence
source of truth; normalized is used for downstream matching only.
"""

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, GUID, new_uuid, utcnow

PAGE_STATUSES = ("success", "low_text", "needs_ocr", "ocr_applied", "ocr_failed", "failed")


class ExtractedPage(Base):
    __tablename__ = "extracted_pages"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("documents.id"), nullable=False, index=True
    )
    analysis_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("analyses.id"), nullable=False, index=True
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    extraction_method: Mapped[str] = mapped_column(String(50), nullable=False)
    extraction_status: Mapped[str] = mapped_column(String(30), nullable=False, default="success")
    original_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    normalized_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    char_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ocr_engine: Mapped[str | None] = mapped_column(String(100), nullable=True)
    ocr_language: Mapped[str | None] = mapped_column(String(50), nullable=True)
    ocr_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    clauses: Mapped[list["ExtractedClause"]] = relationship(
        back_populates="page", cascade="all, delete-orphan"
    )
    tables: Mapped[list["ExtractedTable"]] = relationship(
        back_populates="page", cascade="all, delete-orphan"
    )
