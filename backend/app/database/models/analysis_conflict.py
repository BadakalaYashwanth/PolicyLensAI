"""AnalysisConflict — potentially conflicting policy statements (Step 6 §11).

Conflicts are recorded, never silently resolved: `resolution_status`
stays `open` and `requires_review` is true unless a human (later step)
records an explicit contractual basis for precedence.
"""

import json
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, GUID, new_uuid, utcnow


class AnalysisConflict(Base):
    __tablename__ = "analysis_conflicts"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("documents.id"), nullable=False, index=True
    )
    analysis_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("analyses.id"), nullable=False, index=True
    )
    conflict_type: Mapped[str] = mapped_column(String(80), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="medium")
    description: Mapped[str] = mapped_column(Text, nullable=False)
    # [{"clause_id","page_number","excerpt","value"}, ...]
    related_evidence_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    resolution_status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="open"
    )
    requires_review: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    @property
    def related_evidence(self) -> list[dict]:
        try:
            return json.loads(self.related_evidence_json or "[]")
        except (TypeError, ValueError):
            return []
