"""RuleExecution — audit record of every rule run (Step 6 §5).

One row per rule per analysis attempt, matched or not, so "no rule fired"
is distinguishable from "rules never ran" and `not_matched` is never
mistaken for proof of absence.
"""

import json
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, GUID, new_uuid, utcnow

RULE_STATUSES = (
    "matched",
    "not_matched",
    "insufficient_evidence",
    "requires_review",
    "conflicting_evidence",
)


class RuleExecution(Base):
    __tablename__ = "rule_executions"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("documents.id"), nullable=False, index=True
    )
    analysis_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("analyses.id"), nullable=False, index=True
    )
    rule_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(60), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    extracted_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    clause_id: Mapped[str | None] = mapped_column(
        GUID, ForeignKey("extracted_clauses.id"), nullable=True
    )
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    evidence_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # Structured detail: matched clause ids, values seen, reason, etc.
    detail_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    @property
    def detail(self) -> dict:
        try:
            return json.loads(self.detail_json or "{}")
        except (TypeError, ValueError):
            return {}
