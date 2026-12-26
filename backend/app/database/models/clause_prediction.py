"""ClausePrediction — ML predictions per extracted clause (Step 5 §10).

Predictions are stored SEPARATELY from ExtractedClause: the original
extracted text is never overwritten, and a prediction is never presented
as a verified fact. One row per clause per analysis run; re-running ML
analysis creates a new run (identified by model_version + created_at).
"""

import json
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, GUID, new_uuid, utcnow


class ClausePrediction(Base):
    __tablename__ = "clause_predictions"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("documents.id"), nullable=False, index=True
    )
    analysis_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("analyses.id"), nullable=False, index=True
    )
    clause_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("extracted_clauses.id"), nullable=False, index=True
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)

    # Predicted labels as JSON: [{"label": ..., "probability": ...}, ...]
    predicted_labels_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    # Entities as JSON: [{"type","value","start","end"}, ...] (spans in clause text)
    entities_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    # Restriction identification as JSON: {"is_restriction","matched_labels",...}
    restriction_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    top_label: Mapped[str | None] = mapped_column(String(50), nullable=True)
    top_probability: Mapped[float | None] = mapped_column(Float, nullable=True)
    review_required: Mapped[bool] = mapped_column(default=False, nullable=False)

    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    model_version: Mapped[str] = mapped_column(String(50), nullable=False)
    inference_method: Mapped[str] = mapped_column(
        String(80), nullable=False, default="tfidf_logreg+regex_entities"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    # -- JSON helpers -------------------------------------------------------
    @property
    def predicted_labels(self) -> list[dict]:
        try:
            return json.loads(self.predicted_labels_json or "[]")
        except (TypeError, ValueError):
            return []

    @property
    def entities(self) -> list[dict]:
        try:
            return json.loads(self.entities_json or "[]")
        except (TypeError, ValueError):
            return []

    @property
    def restriction(self) -> dict:
        try:
            return json.loads(self.restriction_json or "{}")
        except (TypeError, ValueError):
            return {}
