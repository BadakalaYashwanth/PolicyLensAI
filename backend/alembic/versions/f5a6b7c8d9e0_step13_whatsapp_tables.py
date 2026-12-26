"""Step 13: WhatsApp deliveries, confirmations, delivery events

Revision ID: f5a6b7c8d9e0
Revises: f3c4d5e6f7a8
Create Date: 2026-12-26
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f5a6b7c8d9e0"
down_revision: Union[str, None] = "f3c4d5e6f7a8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "whatsapp_deliveries",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("report_id", sa.String(36), nullable=True),
        sa.Column("recipient_phone", sa.String(20), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("provider", sa.String(30), nullable=False, server_default="meta"),
        sa.Column("provider_message_id", sa.String(255), nullable=True),
        sa.Column("provider_media_id", sa.String(255), nullable=True),
        sa.Column("template_name", sa.String(100), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="pending_confirmation"),
        sa.Column("failure_reason", sa.String(100), nullable=True),
        sa.Column("failure_detail", sa.Text(), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retry_of_id", sa.String(36), nullable=True),
        sa.Column("idempotency_key", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["report_id"], ["reports.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_whatsapp_deliveries_user_id", "whatsapp_deliveries", ["user_id"])
    op.create_index("ix_whatsapp_deliveries_report_id", "whatsapp_deliveries", ["report_id"])
    op.create_index("ix_whatsapp_deliveries_idempotency_key", "whatsapp_deliveries", ["idempotency_key"])
    op.create_index(
        "ix_whatsapp_deliveries_provider_message", "whatsapp_deliveries", ["provider_message_id"]
    )
    op.create_index(
        "ix_whatsapp_deliveries_user_created", "whatsapp_deliveries", ["user_id", "created_at"]
    )

    op.create_table(
        "whatsapp_confirmations",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("user_id", sa.String(36), nullable=False),
        sa.Column("delivery_id", sa.String(36), nullable=False),
        sa.Column("report_id", sa.String(36), nullable=False),
        sa.Column("recipient_phone", sa.String(20), nullable=False),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["delivery_id"], ["whatsapp_deliveries.id"]),
        sa.ForeignKeyConstraint(["report_id"], ["reports.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_whatsapp_confirmations_token_hash", "whatsapp_confirmations", ["token_hash"], unique=True)
    op.create_index("ix_whatsapp_confirmations_user_id", "whatsapp_confirmations", ["user_id"])
    op.create_index("ix_whatsapp_confirmations_delivery_id", "whatsapp_confirmations", ["delivery_id"])

    op.create_table(
        "whatsapp_delivery_events",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("delivery_id", sa.String(36), nullable=True),
        sa.Column("provider", sa.String(30), nullable=False, server_default="meta"),
        sa.Column("provider_event_id", sa.String(255), nullable=False),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["delivery_id"], ["whatsapp_deliveries.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_whatsapp_delivery_events_provider_event_id",
        "whatsapp_delivery_events",
        ["provider_event_id"],
        unique=True,
    )
    op.create_index("ix_whatsapp_delivery_events_delivery_id", "whatsapp_delivery_events", ["delivery_id"])


def downgrade() -> None:
    op.drop_table("whatsapp_delivery_events")
    op.drop_table("whatsapp_confirmations")
    op.drop_table("whatsapp_deliveries")
