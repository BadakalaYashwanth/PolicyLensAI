"""Email API schemas (Step 12)."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class EmailPreviewRequest(BaseModel):
    report_id: str
    recipient_email: str = Field(min_length=3, max_length=254)
    subject: str | None = Field(default=None, max_length=300)
    message: str | None = Field(default=None, max_length=2000)
    retry_of_delivery_id: str | None = None
    # Step 14: delivery language (validated; defaults to report language).
    language: str | None = None
    @field_validator("language")
    @classmethod
    def _valid_language(cls, v: str | None) -> str | None:
        if v is None:
            return None
        from app.services.translation_service import validate_language

        return validate_language(v)



class EmailPreviewInfo(BaseModel):
    report_id: str
    attachment_filename: str
    attachment_size_bytes: int
    recipient_email: str
    subject: str
    message: str | None
    language: str = "en"


class EmailPreviewResponse(BaseModel):
    delivery_id: str
    confirmation_token: str
    expires_at: str
    preview: EmailPreviewInfo


class EmailConfirmRequest(BaseModel):
    confirmation_token: str = Field(min_length=10, max_length=200)


class EmailSendRequest(BaseModel):
    confirmation_token: str = Field(min_length=10, max_length=200)
    recipient_email: str | None = Field(default=None, max_length=254)
    subject: str | None = Field(default=None, max_length=300)


class EmailDeliveryPublic(BaseModel):
    id: str
    user_id: str
    report_id: str | None
    recipient_email: str
    subject: str
    message: str | None
    provider: str
    provider_message_id: str | None
    status: str
    failure_reason: str | None
    failure_detail: str | None
    retry_count: int
    retry_of_id: str | None
    language: str = "en"
    created_at: datetime | None
    submitted_at: datetime | None
    delivered_at: datetime | None
    updated_at: datetime | None
