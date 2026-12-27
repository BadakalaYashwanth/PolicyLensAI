"""Add unsupervised document categorization & cluster tables.

Revision ID: d1e2f3a4b5c6
Revises: c9d0e1f2a3b4
Create Date: 2026-12-27
"""

from alembic import op
import sqlalchemy as sa

revision = "d1e2f3a4b5c6"
down_revision = "c9d0e1f2a3b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "document_clusters",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("cluster_index", sa.Integer(), nullable=False, unique=True),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("top_keywords_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("centroid_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("document_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("avg_similarity", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("is_new_category", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_document_clusters_cluster_index", "document_clusters", ["cluster_index"])

    op.create_table(
        "document_categorizations",
        sa.Column("id", sa.String(length=36), primary_key=True, nullable=False),
        sa.Column("document_id", sa.String(length=36), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("analysis_id", sa.String(length=36), sa.ForeignKey("analyses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("insurance_category", sa.String(length=120), nullable=False),
        sa.Column("document_type", sa.String(length=80), nullable=False, server_default="policy_document"),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("confidence_level", sa.String(length=30), nullable=False, server_default="uncertain"),
        sa.Column("cluster_id", sa.Integer(), nullable=False, server_default="-1"),
        sa.Column("is_outlier", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("review_required", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("reviewed_by_user", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("top_keywords_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("category_scores_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("type_scores_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("embedding_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("embedding_backend", sa.String(length=120), nullable=False, server_default="tfidf_multilingual"),
        sa.Column("cluster_method", sa.String(length=80), nullable=False, server_default="cosine_similarity"),
        sa.Column("explanation", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_document_categorizations_document_id", "document_categorizations", ["document_id"])
    op.create_index("ix_document_categorizations_analysis_id", "document_categorizations", ["analysis_id"])
    op.create_index("ix_doc_cat_category", "document_categorizations", ["insurance_category"])
    op.create_index("ix_doc_cat_review", "document_categorizations", ["review_required"])


def downgrade() -> None:
    op.drop_index("ix_doc_cat_review", table_name="document_categorizations")
    op.drop_index("ix_doc_cat_category", table_name="document_categorizations")
    op.drop_index("ix_document_categorizations_analysis_id", table_name="document_categorizations")
    op.drop_index("ix_document_categorizations_document_id", table_name="document_categorizations")
    op.drop_table("document_categorizations")
    op.drop_index("ix_document_clusters_cluster_index", table_name="document_clusters")
    op.drop_table("document_clusters")
