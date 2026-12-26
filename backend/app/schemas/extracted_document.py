"""Step 4 extraction schemas (pages/sections/clauses/fields/tables/logs)."""

from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import ORMModel


class ExtractedPageOut(ORMModel):
    id: str
    page_number: int
    extraction_method: str
    extraction_status: str
    normalized_text: str
    char_count: int
    ocr_engine: str | None = None
    ocr_language: str | None = None
    ocr_confidence: float | None = None
    error_message: str | None = None


class ExtractedTextResponse(BaseModel):
    """Page-by-page text for the review UI (original kept server-side)."""

    document_id: str
    pages: list[ExtractedPageOut]
    total_pages: int
    page: int
    page_size: int


class ExtractedSectionOut(ORMModel):
    id: str
    title: str
    category: str
    start_page: int
    end_page: int
    detection_method: str


class ExtractedClauseOut(ORMModel):
    id: str
    section_id: str | None = None
    clause_number: str | None = None
    parent_clause_number: str | None = None
    category: str
    text: str  # normalized text for display; original preserved in DB
    page_number: int
    segmentation_method: str


class ExtractedFieldOut(ORMModel):
    id: str
    field_name: str
    value: str | None = None
    data_type: str
    original_text: str | None = None
    page_number: int | None = None
    clause_id: str | None = None
    extraction_method: str
    confidence: float | None = None
    validation_status: str


class ExtractedTableOut(ORMModel):
    id: str
    page_number: int
    title: str | None = None
    headers: list | None = None
    rows: list | None = None
    validation_status: str


class ProcessingLogOut(ORMModel):
    id: str
    stage: str
    status: str
    message: str | None = None
    page_number: int | None = None
    created_at: datetime


class ProcessingStatusDetail(BaseModel):
    document_id: str
    document_status: str
    analysis_status: str | None = None
    job_status: str | None = None
    extraction_status: str | None = None
    processing_stage: str | None = None
    # Step 5/6 lifecycle + latest analysis id (additive, backward-compatible)
    analysis_id: str | None = None
    ml_status: str | None = None
    hybrid_status: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    logs: list[ProcessingLogOut]


class ReprocessResponse(BaseModel):
    document_id: str
    analysis_id: str
    job_id: str
    status: str
    message: str = "Reprocessing queued"
