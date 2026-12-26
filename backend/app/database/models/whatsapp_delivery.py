"""WhatsApp delivery + confirmation models (Step 13).

Mirrors the Step 12 email lifecycle (preview creates a
`pending_confirmation` delivery + single-use expiring confirmation
bound to user+report+recipient+message snapshot; provider events
stored once for idempotent processing), extended with WhatsApp
statuses (`uploading_media`, `sent`, `delivered`, `read`) and the
provider media id from the Meta media-upload step. `delivered`/`read`
are set only from verified provider webhook events — provider
acceptance is never proof of receipt.

Recipient phone numbers are stored normalized as digits only (Meta
`to` format, country code included, no leading `+`).
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import GUID, Base, new_uuid, utcnow

WHATSAPP_DELIVERY_STATUSES = (
    "pending_confirmation",
    "queued",
    "uploading_media",
    "sending",
    "accepted_by_provider",
    "sent",
    "delivered",
    "read",
    "failed",
    "cancelled",
)


class WhatsAppDelivery(Base):
    __tablename__ = "whatsapp_deliveries"
    __table_args__ = (
        Index("ix_whatsapp_deliveries_user_created", "user_id", "created_at"),
        Index("ix_whatsapp_deliveries_provider_message", "provider_message_id"),
    )

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("users.id"), nullable=False, index=True
    )
    report_id: Mapped[str | None] = mapped_column(
        GUID, ForeignKey("reports.id"), nullable=True, index=True
    )
    # Normalized digits with country code (no leading '+') — Meta format.
    recipient_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    provider: Mapped[str] = mapped_column(String(30), nullable=False, default="meta")
    provider_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    provider_media_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    template_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # Step 14: language the caption/message were composed in.
    language: Mapped[str] = mapped_column(
        String(10), nullable=False, default="en", server_default="en"
    )
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="pending_confirmation"
    )
    failure_reason: Mapped[str | None] = mapped_column(String(100), nullable=True)
    failure_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    retry_of_id: Mapped[str | None] = mapped_column(GUID, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class WhatsAppConfirmation(Base):
    __tablename__ = "whatsapp_confirmations"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    user_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("users.id"), nullable=False, index=True
    )
    delivery_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("whatsapp_deliveries.id"), nullable=False, index=True
    )
    report_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("reports.id"), nullable=False
    )
    # Bound snapshot the token is valid for (recipient manipulation guard).
    recipient_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class WhatsAppDeliveryEvent(Base):
    __tablename__ = "whatsapp_delivery_events"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    delivery_id: Mapped[str | None] = mapped_column(
        GUID, ForeignKey("whatsapp_deliveries.id"), nullable=True, index=True
    )
    provider: Mapped[str] = mapped_column(String(30), nullable=False, default="meta")
    provider_event_id: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True, index=True
    )
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
