"""ExtractedClause — one segmented clause with page traceability (Step 4 §9)."""

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, GUID, new_uuid, utcnow


class ExtractedClause(Base):
    __tablename__ = "extracted_clauses"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("documents.id"), nullable=False, index=True
    )
    analysis_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("analyses.id"), nullable=False, index=True
    )
    page_id: Mapped[str | None] = mapped_column(
        GUID, ForeignKey("extracted_pages.id"), nullable=True, index=True
    )
    section_id: Mapped[str | None] = mapped_column(
        GUID, ForeignKey("extracted_sections.id"), nullable=True, index=True
    )
    clause_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    parent_clause_number: Mapped[str | None] = mapped_column(String(50), nullable=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="unclassified")
    original_text: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    char_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    char_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    segmentation_method: Mapped[str] = mapped_column(
        String(50), nullable=False, default="numbered_clause"
    )
    extraction_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    page: Mapped["ExtractedPage | None"] = relationship(back_populates="clauses")
    section: Mapped["ExtractedSection | None"] = relationship(back_populates="clauses")
