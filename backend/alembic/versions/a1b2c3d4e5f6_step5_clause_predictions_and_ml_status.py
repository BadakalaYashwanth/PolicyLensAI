"""Step 5: clause_predictions table + analyses.ml_status

Revision ID: a1b2c3d4e5f6
Revises: f4de27186301
Create Date: 2026-12-25

Predictions are stored separately from extracted clauses; original text is
never overwritten. ml_status defaults to 'not_started' for existing rows.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.database.base import GUID

revision: str = "a1b2c3d4e5f6"
down_revision: Union[str, None] = "f4de27186301"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # NOT NULL with a non-null server default works on both PostgreSQL and
    # SQLite (SQLite cannot ALTER COLUMN ... SET NOT NULL), and backfills
    # existing rows with 'not_started'.
    op.add_column(
        "analyses",
        sa.Column("ml_status", sa.String(length=30), nullable=False, server_default="not_started"),
    )

    op.create_table(
        "clause_predictions",
        sa.Column("id", GUID(length=36), nullable=False),
        sa.Column("document_id", GUID(length=36), nullable=False),
        sa.Column("analysis_id", GUID(length=36), nullable=False),
        sa.Column("clause_id", GUID(length=36), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("predicted_labels_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("entities_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("restriction_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("top_label", sa.String(length=50), nullable=True),
        sa.Column("top_probability", sa.Float(), nullable=True),
        sa.Column("review_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("model_name", sa.String(length=120), nullable=False),
        sa.Column("model_version", sa.String(length=50), nullable=False),
        sa.Column("inference_method", sa.String(length=80), nullable=False, server_default="tfidf_logreg+regex_entities"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"]),
        sa.ForeignKeyConstraint(["analysis_id"], ["analyses.id"]),
        sa.ForeignKeyConstraint(["clause_id"], ["extracted_clauses.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_clause_predictions_document_id", "clause_predictions", ["document_id"])
    op.create_index("ix_clause_predictions_analysis_id", "clause_predictions", ["analysis_id"])
    op.create_index("ix_clause_predictions_clause_id", "clause_predictions", ["clause_id"])


def downgrade() -> None:
    op.drop_index("ix_clause_predictions_clause_id", table_name="clause_predictions")
    op.drop_index("ix_clause_predictions_analysis_id", table_name="clause_predictions")
    op.drop_index("ix_clause_predictions_document_id", table_name="clause_predictions")
    op.drop_table("clause_predictions")
    op.drop_column("analyses", "ml_status")
