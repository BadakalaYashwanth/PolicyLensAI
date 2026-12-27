"""Pydantic schemas for Unsupervised ML Document Categorization."""

from datetime import datetime

from pydantic import BaseModel, Field


class DocumentCategorizationOut(BaseModel):
    document_id: str
    analysis_id: str | None = None
    insurance_category: str
    document_type: str
    confidence: float
    confidence_level: str
    cluster_id: int
    is_outlier: bool
    review_required: bool
    reviewed_by_user: bool
    top_keywords: list[str]
    category_scores: dict[str, float]
    type_scores: dict[str, float]
    embedding_backend: str
    cluster_method: str
    explanation: str
    updated_at: datetime


class CategorizationReviewRequest(BaseModel):
    insurance_category: str = Field(..., min_length=1, max_length=120)
    document_type: str | None = Field(default=None, max_length=80)


class DocumentClusterOut(BaseModel):
    cluster_index: int
    label: str
    top_keywords: list[str]
    document_count: int
    avg_similarity: float
    is_new_category: bool
    updated_at: datetime


class ReclusterResponse(BaseModel):
    documents_processed: int
    clusters_discovered: int
    method: str
    reduction_method: str
    clusters: list[DocumentClusterOut]
