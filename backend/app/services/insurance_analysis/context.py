"""Analysis context: clauses + ML predictions + extracted fields (Step 6).

Rules operate ONLY on this structured context (stored Step 4 extractions,
Step 5 predictions, Step 4 fields) — never on raw PDF text re-read at
analysis time, so every finding traces to stored evidence.
"""

from dataclasses import dataclass, field as dc_field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.analysis import Analysis
from app.database.models.clause_prediction import ClausePrediction
from app.database.models.document import Document
from app.database.models.extracted_clause import ExtractedClause
from app.database.models.extracted_field import ExtractedField


@dataclass
class ClauseContext:
    clause: ExtractedClause
    prediction: ClausePrediction | None = None

    @property
    def labels(self) -> list[str]:
        if self.prediction is None:
            return []
        return [p.get("label", "") for p in self.prediction.predicted_labels]

    @property
    def label_probs(self) -> dict[str, float]:
        if self.prediction is None:
            return {}
        return {
            p.get("label", ""): float(p.get("probability", 0.0))
            for p in self.prediction.predicted_labels
        }

    def has_label(self, label: str) -> bool:
        return label in self.labels

    @property
    def entities(self) -> list[dict]:
        return self.prediction.entities if self.prediction else []

    def entities_of_type(self, entity_type: str) -> list[dict]:
        return [e for e in self.entities if e.get("type") == entity_type]

    @property
    def review_required(self) -> bool:
        return bool(self.prediction.review_required) if self.prediction else True

    @property
    def text(self) -> str:
        return self.clause.original_text or ""

    @property
    def evidence_ref(self) -> dict:
        return {
            "clause_id": self.clause.id,
            "page_number": self.clause.page_number,
            "excerpt": self.clause.original_text,
        }


@dataclass
class AnalysisContext:
    document: Document
    analysis: Analysis
    clauses: list[ClauseContext] = dc_field(default_factory=list)
    fields: dict[str, ExtractedField] = dc_field(default_factory=dict)
    max_page: int = 0
    model_version: str | None = None

    # -- helpers ------------------------------------------------------------
    def with_label(self, label: str) -> list[ClauseContext]:
        return [c for c in self.clauses if c.has_label(label)]

    def field(self, name: str) -> ExtractedField | None:
        return self.fields.get(name)

    def field_value(self, name: str) -> str | None:
        f = self.fields.get(name)
        if f is None:
            return None
        return f.value  # None when not_found (never guessed)

    def field_found(self, name: str) -> bool:
        f = self.fields.get(name)
        return bool(f and f.value)

    def all_entities(self, entity_type: str) -> list[tuple[ClauseContext, dict]]:
        out = []
        for c in self.clauses:
            for e in c.entities_of_type(entity_type):
                out.append((c, e))
        return out

    def clause_by_id(self, clause_id: str) -> ClauseContext | None:
        for c in self.clauses:
            if c.clause.id == clause_id:
                return c
        return None

    def ml_snapshot(self, cc: ClauseContext) -> dict:
        if cc.prediction is None:
            return {"labels": [], "top_candidate": None, "model_version": None}
        return {
            "labels": cc.prediction.predicted_labels,
            "top_candidate": (
                {"label": cc.prediction.top_label, "probability": cc.prediction.top_probability}
                if cc.prediction.top_label
                else None
            ),
            "model_version": cc.prediction.model_version,
            "review_required": bool(cc.prediction.review_required),
        }


async def load_context(db: AsyncSession, *, document: Document, analysis: Analysis) -> AnalysisContext:
    clauses = list(
        (
            await db.scalars(
                select(ExtractedClause)
                .where(ExtractedClause.analysis_id == analysis.id)
                .order_by(ExtractedClause.page_number.asc(), ExtractedClause.id.asc())
            )
        ).all()
    )
    predictions = list(
        (
            await db.scalars(
                select(ClausePrediction).where(ClausePrediction.analysis_id == analysis.id)
            )
        ).all()
    )
    pred_by_clause = {p.clause_id: p for p in predictions}
    fields = list(
        (
            await db.scalars(
                select(ExtractedField).where(ExtractedField.analysis_id == analysis.id)
            )
        ).all()
    )
    model_version = predictions[0].model_version if predictions else None
    return AnalysisContext(
        document=document,
        analysis=analysis,
        clauses=[ClauseContext(clause=c, prediction=pred_by_clause.get(c.id)) for c in clauses],
        fields={f.field_name: f for f in fields},
        max_page=max((c.page_number for c in clauses), default=0),
        model_version=model_version,
    )
