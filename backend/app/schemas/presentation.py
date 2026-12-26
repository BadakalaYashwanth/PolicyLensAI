"""Step 7 presentation API schemas."""

from pydantic import BaseModel, Field

from app.database.models.finding_feedback import FEEDBACK_TYPES


class PresentationListResponse(BaseModel):
    analysis_id: str
    items: list = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 50


class FindingEvidenceOut(BaseModel):
    finding_id: str
    analysis_id: str
    kind: str
    title: str
    category: str | None = None
    page_number: int | None = None
    clause_id: str | None = None
    section_title: str | None = None
    supporting_excerpt: str | None = None
    original_clause_text: str | None = None
    evidence_status: str | None = None
    validation_status: str | None = None
    priority: str | None = None
    evidence: list = Field(default_factory=list)


class FeedbackCreate(BaseModel):
    feedback_type: str = Field(pattern="^(" + "|".join(FEEDBACK_TYPES) + ")$")
    comment: str | None = Field(default=None, max_length=1000)


class FeedbackOut(BaseModel):
    id: str
    analysis_id: str
    finding_id: str
    feedback_type: str
    comment: str | None = None
    created_at: str | None = None
