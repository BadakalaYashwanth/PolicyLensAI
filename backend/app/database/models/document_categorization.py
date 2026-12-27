"""Database models for Unsupervised ML Document Categorization & Clustering."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, GUID, new_uuid, utcnow


class DocumentCluster(Base):
    """Stores discovered unsupervised clusters for continuous learning."""

    __tablename__ = "document_clusters"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    cluster_index: Mapped[int] = mapped_column(Integer, nullable=False, unique=True, index=True)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    top_keywords_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    centroid_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    document_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    avg_similarity: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_new_category: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class DocumentCategorization(Base):
    """Stores unsupervised categorization result & embedding for one document."""

    __tablename__ = "document_categorizations"
    __table_args__ = (
        Index("ix_doc_cat_category", "insurance_category"),
        Index("ix_doc_cat_review", "review_required"),
    )

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    analysis_id: Mapped[str | None] = mapped_column(
        GUID, ForeignKey("analyses.id", ondelete="SET NULL"), nullable=True, index=True
    )
    insurance_category: Mapped[str] = mapped_column(String(120), nullable=False)
    document_type: Mapped[str] = mapped_column(String(80), nullable=False, default="policy_document")
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    confidence_level: Mapped[str] = mapped_column(String(30), nullable=False, default="uncertain")
    cluster_id: Mapped[int] = mapped_column(Integer, nullable=False, default=-1)
    is_outlier: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    review_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    reviewed_by_user: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    top_keywords_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    category_scores_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    type_scores_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    embedding_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    embedding_backend: Mapped[str] = mapped_column(String(120), nullable=False, default="tfidf_multilingual")
    cluster_method: Mapped[str] = mapped_column(String(80), nullable=False, default="cosine_similarity")
    explanation: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
