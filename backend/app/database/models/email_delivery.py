"""Email delivery + confirmation models (Step 12).

A delivery row is created at preview time (`pending_confirmation`)
and follows the provider lifecycle afterwards. Confirmations are
single-use, expiring tokens (stored SHA-256-hashed) bound to one
user + report + recipient + content snapshot. Provider webhook
events are stored once (unique provider_event_id) for idempotent
processing. `accepted_by_provider` is NOT `delivered` — the latter
is set only from provider events.
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import GUID, Base, new_uuid, utcnow

EMAIL_DELIVERY_STATUSES = (
    "pending_confirmation",
    "queued",
    "sending",
    "accepted_by_provider",
    "delivered",
    "failed",
    "bounced",
    "cancelled",
)


class EmailDelivery(Base):
    __tablename__ = "email_deliveries"
    __table_args__ = (
        Index("ix_email_deliveries_user_created", "user_id", "created_at"),
        Index("ix_email_deliveries_provider_message", "provider_message_id"),
    )

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("users.id"), nullable=False, index=True
    )
    report_id: Mapped[str | None] = mapped_column(
        GUID, ForeignKey("reports.id"), nullable=True, index=True
    )
    recipient_email: Mapped[str] = mapped_column(String(254), nullable=False)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Step 14: language the subject/body were composed in.
    language: Mapped[str] = mapped_column(
        String(10), nullable=False, default="en", server_default="en"
    )
    provider: Mapped[str] = mapped_column(String(30), nullable=False, default="resend")
    provider_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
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
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class EmailConfirmation(Base):
    __tablename__ = "email_confirmations"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    user_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("users.id"), nullable=False, index=True
    )
    delivery_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("email_deliveries.id"), nullable=False, index=True
    )
    report_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("reports.id"), nullable=False
    )
    # Bound snapshot the token is valid for (recipient manipulation guard).
    recipient_email: Mapped[str] = mapped_column(String(254), nullable=False)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class EmailDeliveryEvent(Base):
    __tablename__ = "email_delivery_events"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    delivery_id: Mapped[str | None] = mapped_column(
        GUID, ForeignKey("email_deliveries.id"), nullable=True, index=True
    )
    provider: Mapped[str] = mapped_column(String(30), nullable=False, default="resend")
    provider_event_id: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True, index=True
    )
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
