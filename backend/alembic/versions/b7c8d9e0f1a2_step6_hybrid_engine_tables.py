"""Step 6: hybrid engine tables + analyses.hybrid_status

Revision ID: b7c8d9e0f1a2
Revises: a1b2c3d4e5f6
Create Date: 2026-12-25

Adds insurance_findings, rule_executions, analysis_conflicts and
analyses.hybrid_status. Existing rows/data preserved; new status
backfilled to 'not_started' via server default.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.database.base import GUID

revision: str = "b7c8d9e0f1a2"
down_revision: Union[str, None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "analyses",
        sa.Column("hybrid_status", sa.String(length=30), nullable=False, server_default="not_started"),
    )
    op.create_table(
        "insurance_findings",
        sa.Column("id", GUID(length=36), nullable=False),
        sa.Column("document_id", GUID(length=36), nullable=False),
        sa.Column("analysis_id", GUID(length=36), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("detailed_explanation", sa.Text(), nullable=False, server_default=""),
        sa.Column("explanation_method", sa.String(length=80), nullable=False, server_default="template"),
        sa.Column("extracted_value", sa.Text(), nullable=True),
        sa.Column("original_clause_text", sa.Text(), nullable=True),
        sa.Column("supporting_excerpt", sa.Text(), nullable=True),
        sa.Column("evidence_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("clause_id", GUID(length=36), nullable=True),
        sa.Column("rule_id", sa.String(length=80), nullable=True),
        sa.Column("ml_prediction_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("model_version", sa.String(length=50), nullable=True),
        sa.Column("evidence_status", sa.String(length=40), nullable=False, server_default="not_found"),
        sa.Column("validation_status", sa.String(length=40), nullable=False, server_default="requires_human_review"),
        sa.Column("confidence_metadata_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("requires_review", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"]),
        sa.ForeignKeyConstraint(["analysis_id"], ["analyses.id"]),
        sa.ForeignKeyConstraint(["clause_id"], ["extracted_clauses.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_insurance_findings_document_id", "insurance_findings", ["document_id"])
    op.create_index("ix_insurance_findings_analysis_id", "insurance_findings", ["analysis_id"])
    op.create_index("ix_insurance_findings_category", "insurance_findings", ["category"])
    op.create_index("ix_insurance_findings_clause_id", "insurance_findings", ["clause_id"])

    op.create_table(
        "rule_executions",
        sa.Column("id", GUID(length=36), nullable=False),
        sa.Column("document_id", GUID(length=36), nullable=False),
        sa.Column("analysis_id", GUID(length=36), nullable=False),
        sa.Column("rule_id", sa.String(length=80), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("extracted_value", sa.Text(), nullable=True),
        sa.Column("clause_id", GUID(length=36), nullable=True),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("evidence_status", sa.String(length=40), nullable=True),
        sa.Column("detail_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"]),
        sa.ForeignKeyConstraint(["analysis_id"], ["analyses.id"]),
        sa.ForeignKeyConstraint(["clause_id"], ["extracted_clauses.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_rule_executions_document_id", "rule_executions", ["document_id"])
    op.create_index("ix_rule_executions_analysis_id", "rule_executions", ["analysis_id"])
    op.create_index("ix_rule_executions_rule_id", "rule_executions", ["rule_id"])

    op.create_table(
        "analysis_conflicts",
        sa.Column("id", GUID(length=36), nullable=False),
        sa.Column("document_id", GUID(length=36), nullable=False),
        sa.Column("analysis_id", GUID(length=36), nullable=False),
        sa.Column("conflict_type", sa.String(length=80), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False, server_default="medium"),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("related_evidence_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("resolution_status", sa.String(length=30), nullable=False, server_default="open"),
        sa.Column("requires_review", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"]),
        sa.ForeignKeyConstraint(["analysis_id"], ["analyses.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_analysis_conflicts_document_id", "analysis_conflicts", ["document_id"])
    op.create_index("ix_analysis_conflicts_analysis_id", "analysis_conflicts", ["analysis_id"])


def downgrade() -> None:
    op.drop_index("ix_analysis_conflicts_analysis_id", table_name="analysis_conflicts")
    op.drop_index("ix_analysis_conflicts_document_id", table_name="analysis_conflicts")
    op.drop_table("analysis_conflicts")
    op.drop_index("ix_rule_executions_rule_id", table_name="rule_executions")
    op.drop_index("ix_rule_executions_analysis_id", table_name="rule_executions")
    op.drop_index("ix_rule_executions_document_id", table_name="rule_executions")
    op.drop_table("rule_executions")
    op.drop_index("ix_insurance_findings_clause_id", table_name="insurance_findings")
    op.drop_index("ix_insurance_findings_category", table_name="insurance_findings")
    op.drop_index("ix_insurance_findings_analysis_id", table_name="insurance_findings")
    op.drop_index("ix_insurance_findings_document_id", table_name="insurance_findings")
    op.drop_table("insurance_findings")
    op.drop_column("analyses", "hybrid_status")
