"""ExtractedTable — structured table captured from a page (Step 4 §11)."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import JSONVariant, Base, GUID, new_uuid, utcnow


class ExtractedTable(Base):
    __tablename__ = "extracted_tables"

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
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    headers: Mapped[list | None] = mapped_column(JSONVariant, nullable=True)
    rows: Mapped[list | None] = mapped_column(JSONVariant, nullable=True)
    original_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    extraction_method: Mapped[str] = mapped_column(
        String(50), nullable=False, default="pymupdf_find_tables"
    )
    # ok | needs_review (unreliable structure is never promoted to fields)
    validation_status: Mapped[str] = mapped_column(String(40), nullable=False, default="ok")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    page: Mapped["ExtractedPage | None"] = relationship(back_populates="tables")
