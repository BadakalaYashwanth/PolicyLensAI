"""Step 5 ML result schemas.

All payloads are explicitly PREDICTIONS — field names and the
`disclaimer` make clear these are model outputs, not verified facts,
and never final Pros/Cons (Step 7).
"""

from pydantic import BaseModel, Field

PREDICTION_DISCLAIMER = (
    "These are automated model predictions with supporting evidence spans. "
    "They are not verified facts and not a final assessment of the policy. "
    "Low-confidence predictions are flagged for human review."
)


class PredictedLabelOut(BaseModel):
    label: str
    probability: float


class EntityOut(BaseModel):
    type: str
    value: str
    start: int
    end: int


class RestrictionOut(BaseModel):
    is_restriction: bool = False
    matched_labels: list[str] = Field(default_factory=list)
    matched_entities: list[EntityOut] = Field(default_factory=list)
    critical_labels: list[str] = Field(default_factory=list)


class ClauseMLResultOut(BaseModel):
    clause_id: str
    clause_number: str | None = None
    page_number: int
    original_text: str
    predicted_labels: list[PredictedLabelOut] = Field(default_factory=list)
    top_candidate: PredictedLabelOut | None = None
    entities: list[EntityOut] = Field(default_factory=list)
    restriction: RestrictionOut = Field(default_factory=RestrictionOut)
    review_required: bool = False
    model_name: str | None = None
    model_version: str | None = None


class MLResultsResponse(BaseModel):
    document_id: str
    analysis_id: str | None = None
    ml_status: str
    model_available: bool = False
    model_name: str | None = None
    model_version: str | None = None
    review_threshold: float | None = None
    disclaimer: str = PREDICTION_DISCLAIMER
    clauses: list[ClauseMLResultOut] = Field(default_factory=list)
    total_clauses: int = 0
    clauses_with_predictions: int = 0
    clauses_review_required: int = 0
    restrictions_found: int = 0
    page: int = 1
    page_size: int = 50


class ClausePredictionOut(BaseModel):
    id: str
    clause_id: str
    page_number: int
    predicted_labels: list[PredictedLabelOut] = Field(default_factory=list)
    entities: list[EntityOut] = Field(default_factory=list)
    restriction: RestrictionOut = Field(default_factory=RestrictionOut)
    top_label: str | None = None
    top_probability: float | None = None
    review_required: bool = False
    model_name: str
    model_version: str
    inference_method: str


class ClausePredictionListResponse(BaseModel):
    document_id: str
    items: list[ClausePredictionOut] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 50
    ml_status: str = "not_started"
    model_version: str | None = None


class ExtractedEntityOut(BaseModel):
    clause_id: str
    page_number: int
    type: str
    value: str
    start: int
    end: int


class ExtractedEntitiesResponse(BaseModel):
    document_id: str
    items: list[ExtractedEntityOut] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 50


class RunMLAnalysisResponse(BaseModel):
    document_id: str
    analysis_id: str
    ml_status: str
    message: str


class ModelInfoOut(BaseModel):
    model_available: bool = False
    model_name: str | None = None
    model_version: str | None = None
    architecture: str | None = None
    labels: list[str] = Field(default_factory=list)
    training_dataset_version: str | None = None
    label_schema_version: str | None = None
    training_date: str | None = None
    review_threshold: float | None = None
    dataset_sizes: dict | None = None
    known_limitations: list[str] = Field(default_factory=list)
