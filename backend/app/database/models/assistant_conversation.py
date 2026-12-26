"""AssistantConversation + AssistantMessage (Step 8 §5/§8).

Conversations are bound to (user, document, analysis). Messages persist
question, answer, evidence snapshot and generation metadata. Context
resolution uses the last intent stored in message metadata — the whole
history is never re-sent to a model by default.
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, GUID, new_uuid, utcnow


class AssistantConversation(Base):
    __tablename__ = "assistant_conversations"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("users.id"), nullable=False, index=True
    )
    document_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("documents.id"), nullable=False, index=True
    )
    analysis_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("analyses.id"), nullable=False, index=True
    )
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Step 14: language answers are given in for this conversation.
    language: Mapped[str] = mapped_column(
        String(10), nullable=False, default="en", server_default="en"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class AssistantMessage(Base):
    __tablename__ = "assistant_messages"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    conversation_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("assistant_conversations.id"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str] = mapped_column(
        String(10), nullable=False, default="en", server_default="en"
    )
    intent: Mapped[str | None] = mapped_column(String(60), nullable=True)
    evidence_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # Assistant-only metadata as JSON text: evidence refs, follow-ups,
    # explanation_method, prompt_version, latency_ms, retrieval info.
    metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
