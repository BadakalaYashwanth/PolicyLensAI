"""Analysis model — one analysis attempt against a document.

Future result payloads live here as structured JSON (`overview`) and in
`analysis_findings` rows (pros/cons/questions). Step 3 creates the structures
only; no analysis content is generated yet.
"""

from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import JSONVariant, Base, GUID, new_uuid, utcnow

ANALYSIS_STATUSES = ("queued", "processing", "completed", "failed", "cancelled")


class Analysis(Base):
    __tablename__ = "analyses"
    __table_args__ = (Index("ix_analyses_document_created", "document_id", "created_at"),)

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("documents.id"), nullable=False, index=True
    )
    owner_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("users.id"), nullable=False, index=True
    )
    analysis_status: Mapped[str] = mapped_column(
        Enum(*ANALYSIS_STATUSES, name="analysis_status"),
        nullable=False,
        default="queued",
    )
    # Structured Policy Overview payload (keys per Step 3 §9). Null until the
    # Step 4 extraction pipeline populates it from extracted fields.
    overview: Mapped[dict | None] = mapped_column(JSONVariant, nullable=True)
    # Step 4 extraction lifecycle for this attempt:
    # not_started | processing | completed | failed | review_required
    extraction_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="not_started"
    )
    # Step 5 ML lifecycle for this attempt (predictions, not verified facts):
    # not_started | processing | completed | failed | unavailable
    ml_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="not_started", server_default="not_started"
    )
    # Step 6 hybrid-engine lifecycle for this attempt:
    # not_started | processing | completed | failed
    hybrid_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="not_started", server_default="not_started"
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    document: Mapped["Document"] = relationship(back_populates="analyses")
    findings: Mapped[list["AnalysisFinding"]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan"
    )
    jobs: Mapped[list["AnalysisJob"]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan"
    )
