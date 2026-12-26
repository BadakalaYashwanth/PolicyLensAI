"""Report schemas (Step 10)."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator

REPORT_TYPES = ("full", "executive")


class ReportPublic(BaseModel):
    id: str
    document_id: str
    analysis_id: str | None
    owner_id: str
    status: str
    report_type: str = "full"
    version: int = 1
    language: str
    translation_status: str = "source"
    original_language: str = "en"
    error_message: str | None = None
    file_size_bytes: int | None = None
    download_available: bool = False
    is_stale: bool = False
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ReportGenerateRequest(BaseModel):
    document_id: str
    analysis_id: str | None = None
    report_type: str = Field(default="full", pattern="^(full|executive)$")
    format: str = Field(default="pdf", pattern="^(pdf)$")
    language: str = "en"

    @field_validator("language")
    @classmethod
    def _valid_language(cls, v: str) -> str:
        from app.services.translation_service import validate_language

        return validate_language(v)


class ReportLegacyGenerateRequest(BaseModel):
    """Back-compat payload for POST /documents/{id}/report/generate."""

    language: str = "en"
    variant: str = "detailed"

    @field_validator("language")
    @classmethod
    def _valid_language(cls, v: str) -> str:
        from app.services.translation_service import validate_language

        return validate_language(v)
