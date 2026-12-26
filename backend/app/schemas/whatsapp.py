"""WhatsApp API schemas (Step 13)."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class WhatsAppPreviewRequest(BaseModel):
    report_id: str
    recipient_phone: str = Field(min_length=7, max_length=32)
    message: str | None = Field(default=None, max_length=600)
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



class WhatsAppPreviewInfo(BaseModel):
    report_id: str
    attachment_filename: str
    attachment_size_bytes: int
    recipient_phone: str
    message: str | None
    template_name: str | None
    messaging_note: str
    language: str = "en"


class WhatsAppPreviewResponse(BaseModel):
    delivery_id: str
    confirmation_token: str
    expires_at: str
    preview: WhatsAppPreviewInfo


class WhatsAppConfirmRequest(BaseModel):
    confirmation_token: str = Field(min_length=10, max_length=200)


class WhatsAppSendRequest(BaseModel):
    confirmation_token: str = Field(min_length=10, max_length=200)
    recipient_phone: str | None = Field(default=None, max_length=32)
    message: str | None = Field(default=None, max_length=600)


class WhatsAppDeliveryPublic(BaseModel):
    id: str
    user_id: str
    report_id: str | None
    recipient_phone: str
    message: str | None
    provider: str
    provider_message_id: str | None
    provider_media_id: str | None
    template_name: str | None
    status: str
    failure_reason: str | None
    failure_detail: str | None
    retry_count: int
    retry_of_id: str | None
    language: str = "en"
    created_at: datetime | None
    submitted_at: datetime | None
    delivered_at: datetime | None
    read_at: datetime | None
    updated_at: datetime | None
