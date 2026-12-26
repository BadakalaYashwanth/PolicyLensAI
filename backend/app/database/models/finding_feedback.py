"""FindingFeedback — user feedback on presentation findings (Step 7 §12).

Stored for human review/dataset improvement. Never fed back into trained
models automatically.
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, GUID, new_uuid, utcnow

FEEDBACK_TYPES = (
    "helpful",
    "unclear",
    "evidence_mismatch",
    "incorrect_explanation",
    "missing_information",
)


class FindingFeedback(Base):
    __tablename__ = "finding_feedback"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    analysis_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("analyses.id"), nullable=False, index=True
    )
    # AnalysisFinding (pro/con/question) the feedback refers to.
    finding_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("analysis_findings.id"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("users.id"), nullable=False, index=True
    )
    feedback_type: Mapped[str] = mapped_column(String(40), nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
