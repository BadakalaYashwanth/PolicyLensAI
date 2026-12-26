"""Step 8 assistant API schemas."""

from pydantic import BaseModel, Field, field_validator


class ConversationCreate(BaseModel):
    document_id: str
    analysis_id: str | None = None
    # Step 14: optional language for this conversation (validated).
    language: str | None = None

    @field_validator("language")
    @classmethod
    def _valid_language(cls, v: str | None) -> str | None:
        if v is None:
            return None
        from app.services.translation_service import validate_language

        return validate_language(v)


class ConversationOut(BaseModel):
    id: str
    document_id: str
    analysis_id: str
    title: str | None = None
    language: str = "en"
    created_at: str | None = None
    updated_at: str | None = None
    initial_suggestions: list[str] = Field(default_factory=list)


class EvidenceRefOut(BaseModel):
    clause_id: str | None = None
    page_number: int | None = None
    excerpt: str | None = None
    section_name: str | None = None
    clause_category: str | None = None
    retrieval_score: float | None = None
    embedding_model_version: str | None = None


class MessageOut(BaseModel):
    id: str
    conversation_id: str
    role: str
    content: str
    intent: str | None = None
    evidence_status: str | None = None
    explanation: str | None = None
    evidence: list[EvidenceRefOut] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    follow_up_suggestions: list[str] = Field(default_factory=list)
    explanation_method: str | None = None
    model_version: str | None = None
    # Step 14: language of this message + how its text was localized.
    language: str = "en"
    translation_status: str | None = None
    created_at: str | None = None


class ConversationDetailOut(BaseModel):
    conversation: ConversationOut
    messages: list[MessageOut] = Field(default_factory=list)


class SendMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=1000)
    # Step 14: answer in this language for this exchange (validated).
    # When supplied it also becomes the conversation's language.
    language: str | None = None

    @field_validator("language")
    @classmethod
    def _valid_language(cls, v: str | None) -> str | None:
        if v is None:
            return None
        from app.services.translation_service import validate_language

        return validate_language(v)


class SendMessageResponse(BaseModel):
    user_message: MessageOut
    assistant_message: MessageOut
