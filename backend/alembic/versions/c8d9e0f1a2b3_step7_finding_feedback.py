"""Step 7: finding_feedback table

Revision ID: c8d9e0f1a2b3
Revises: b7c8d9e0f1a2
Create Date: 2026-12-25

Pros/Cons/Questions reuse the existing analysis_findings table (Step 3);
only the feedback table is new.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.database.base import GUID

revision: str = "c8d9e0f1a2b3"
down_revision: Union[str, None] = "b7c8d9e0f1a2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "finding_feedback",
        sa.Column("id", GUID(length=36), nullable=False),
        sa.Column("analysis_id", GUID(length=36), nullable=False),
        sa.Column("finding_id", GUID(length=36), nullable=False),
        sa.Column("user_id", GUID(length=36), nullable=False),
        sa.Column("feedback_type", sa.String(length=40), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["analysis_id"], ["analyses.id"]),
        sa.ForeignKeyConstraint(["finding_id"], ["analysis_findings.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_finding_feedback_analysis_id", "finding_feedback", ["analysis_id"])
    op.create_index("ix_finding_feedback_finding_id", "finding_feedback", ["finding_id"])
    op.create_index("ix_finding_feedback_user_id", "finding_feedback", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_finding_feedback_user_id", table_name="finding_feedback")
    op.drop_index("ix_finding_feedback_finding_id", table_name="finding_feedback")
    op.drop_index("ix_finding_feedback_analysis_id", table_name="finding_feedback")
    op.drop_table("finding_feedback")
