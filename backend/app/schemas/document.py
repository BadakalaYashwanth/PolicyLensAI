"""Document schemas. Internal storage paths are never exposed."""

from datetime import datetime

from pydantic import BaseModel

from app.schemas.common import ORMModel


class DocumentUploadResponse(BaseModel):
    document_id: str
    filename: str
    status: str
    message: str = "Document uploaded successfully"


class DocumentPublic(ORMModel):
    id: str
    original_filename: str
    file_size: int
    mime_type: str
    processing_status: str
    uploaded_at: datetime
    updated_at: datetime


class DocumentListResponse(BaseModel):
    items: list[DocumentPublic]
    total: int
    page: int
    page_size: int


class DocumentStatusResponse(BaseModel):
    document_id: str
    filename: str
    document_status: str
    analysis_status: str | None = None
    job_status: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    uploaded_at: datetime
    updated_at: datetime
    # Step 4 granular pipeline stage (validating, extracting_text, …) and
    # extraction lifecycle, when an analysis exists.
    processing_stage: str | None = None
    extraction_status: str | None = None
    # Step 5/6 lifecycle (additive, backward-compatible)
    analysis_id: str | None = None
    ml_status: str | None = None
    hybrid_status: str | None = None
