"""InsuranceFinding — one hybrid-engine finding (Step 6 §9).

Distinct from Step 3 `AnalysisFinding` (pro/con/question for Step 7):
these rows are evidence-grounded intermediate findings with rule, ML,
validation and explanation metadata. Nullable fields stay null when the
evidence does not support a value — never invented.
"""

import json
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, GUID, new_uuid, utcnow

# evidence_status: explicitly_stated | derived | partially_supported | not_found | ambiguous | conflicting
# validation_status: verified_excerpt | partially_supported | unsupported | conflicting | requires_human_review


class InsuranceFinding(Base):
    __tablename__ = "insurance_findings"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("documents.id"), nullable=False, index=True
    )
    analysis_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("analyses.id"), nullable=False, index=True
    )
    category: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    detailed_explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    explanation_method: Mapped[str] = mapped_column(
        String(80), nullable=False, default="template"
    )
    extracted_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    original_clause_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    supporting_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    # [{"clause_id","page_number","excerpt"}, ...] for multi-clause support
    evidence_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    clause_id: Mapped[str | None] = mapped_column(
        GUID, ForeignKey("extracted_clauses.id"), nullable=True, index=True
    )
    rule_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    # ML snapshot: {"labels":[...], "top_candidate":{...}, "model_version":...}
    ml_prediction_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    model_version: Mapped[str | None] = mapped_column(String(50), nullable=True)
    evidence_status: Mapped[str] = mapped_column(String(40), nullable=False, default="not_found")
    validation_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="requires_human_review"
    )
    # {"top_probability":..., "review_required":..., "retrieval": {...}}
    confidence_metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    requires_review: Mapped[bool] = mapped_column(default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    # -- JSON helpers -------------------------------------------------------
    @property
    def evidence(self) -> list[dict]:
        try:
            return json.loads(self.evidence_json or "[]")
        except (TypeError, ValueError):
            return []

    @property
    def ml_prediction(self) -> dict:
        try:
            return json.loads(self.ml_prediction_json or "{}")
        except (TypeError, ValueError):
            return {}

    @property
    def confidence_metadata(self) -> dict:
        try:
            return json.loads(self.confidence_metadata_json or "{}")
        except (TypeError, ValueError):
            return {}
