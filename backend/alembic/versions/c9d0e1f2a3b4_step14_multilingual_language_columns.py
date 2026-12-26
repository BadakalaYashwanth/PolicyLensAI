"""Step 14: multilingual language columns

Adds the persistent language metadata required by Step 14 (docs/
multilingual-architecture.md):

- ``users.preferred_language`` — the user's saved preference (default
  ``en``). Backend-validated against the 10 supported codes.
- ``reports.translation_status`` / ``reports.original_language`` — how
  the report's localized text was produced (``source`` when English,
  ``deterministic_template`` / ``machine_translation`` /
  ``fallback_english`` otherwise); the original policy language stays
  recorded beside the translation.
- ``assistant_conversations.language`` / ``assistant_messages.language``
  — conversation and per-message language, so the assistant answers in
  the language the user selected for that exchange.

Stored analysis evidence is untouched: translations are presentation
only (§4/§6 of the Step 14 brief).

Revision ID: c9d0e1f2a3b4
Revises: f5a6b7c8d9e0
Create Date: 2026-12-25
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "c9d0e1f2a3b4"
down_revision: Union[str, None] = "f5a6b7c8d9e0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("preferred_language", sa.String(10), nullable=False, server_default="en")
        )
    with op.batch_alter_table("reports", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("translation_status", sa.String(30), nullable=False, server_default="source")
        )
        batch_op.add_column(
            sa.Column("original_language", sa.String(10), nullable=False, server_default="en")
        )
    with op.batch_alter_table("assistant_conversations", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("language", sa.String(10), nullable=False, server_default="en")
        )
    with op.batch_alter_table("assistant_messages", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("language", sa.String(10), nullable=False, server_default="en")
        )
    with op.batch_alter_table("email_deliveries", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("language", sa.String(10), nullable=False, server_default="en")
        )
    with op.batch_alter_table("whatsapp_deliveries", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("language", sa.String(10), nullable=False, server_default="en")
        )


def downgrade() -> None:
    with op.batch_alter_table("whatsapp_deliveries", schema=None) as batch_op:
        batch_op.drop_column("language")
    with op.batch_alter_table("email_deliveries", schema=None) as batch_op:
        batch_op.drop_column("language")
    with op.batch_alter_table("assistant_messages", schema=None) as batch_op:
        batch_op.drop_column("language")
    with op.batch_alter_table("assistant_conversations", schema=None) as batch_op:
        batch_op.drop_column("language")
    with op.batch_alter_table("reports", schema=None) as batch_op:
        batch_op.drop_column("original_language")
        batch_op.drop_column("translation_status")
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_column("preferred_language")
