"""AnalysisFinding model — prepared result structure (Step 3 §9).

Rows are populated by later steps (insurance engine / ML / RAG). Step 3 only
establishes the schema; it never inserts fabricated findings.
"""

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import JSONVariant, Base, GUID, new_uuid, utcnow

# kind: pro | con | question
FINDING_KINDS = ("pro", "con", "question")


class AnalysisFinding(Base):
    __tablename__ = "analysis_findings"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    analysis_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("analyses.id"), nullable=False, index=True
    )
    document_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("documents.id"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    # Why-it-matters (pros) / potential impact (cons) / reason (questions).
    importance: Mapped[str | None] = mapped_column(Text, nullable=True)
    supporting_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    clause_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    evidence_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # Structured extras for pros/cons/questions (e.g. related condition).
    extra: Mapped[dict | None] = mapped_column(JSONVariant, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    analysis: Mapped["Analysis"] = relationship(back_populates="findings")
