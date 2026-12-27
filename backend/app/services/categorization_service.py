"""Service layer for Unsupervised ML Document Categorization & Continuous Learning."""

from __future__ import annotations

import json
import logging

import numpy as np
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.document import Document
from app.database.models.document_categorization import (
    DocumentCategorization,
    DocumentCluster,
)
from app.database.models.extracted_page import ExtractedPage
from ml.unsupervised.categories import ALL_CATEGORY_NAMES
from ml.unsupervised.engine import UnsupervisedCategorizer

logger = logging.getLogger("policylens.categorization")

# Reuse a single engine instance across requests to avoid reloading models.
_engine: UnsupervisedCategorizer | None = None


def get_categorizer() -> UnsupervisedCategorizer:
    global _engine
    if _engine is None:
        _engine = UnsupervisedCategorizer()
    return _engine


async def _get_document_text(db: AsyncSession, document_id: str) -> str:
    pages = list(
        (
            await db.scalars(
                select(ExtractedPage)
                .where(ExtractedPage.document_id == document_id)
                .order_by(ExtractedPage.page_number.asc())
            )
        ).all()
    )
    if not pages:
        return ""
    parts = [p.cleaned_text or p.raw_text or "" for p in pages]
    return "\n".join(part for part in parts if part.strip())


async def _load_existing_centroids(
    db: AsyncSession,
) -> dict[int, tuple[str, np.ndarray]]:
    clusters = list((await db.scalars(select(DocumentCluster))).all())
    centroids: dict[int, tuple[str, np.ndarray]] = {}
    for c in clusters:
        try:
            vec = json.loads(c.centroid_json)
            if isinstance(vec, list) and vec:
                centroids[c.cluster_index] = (c.label, np.asarray(vec, dtype=np.float32))
        except Exception:  # noqa: BLE001
            continue
    return centroids


async def categorize_document(
    db: AsyncSession,
    *,
    document: Document,
    analysis_id: str | None = None,
    raw_text: str | None = None,
) -> DocumentCategorization:
    """Categorize a single document using the unsupervised ML engine and persist it."""
    text = raw_text if raw_text is not None else await _get_document_text(db, document.id)
    centroids = await _load_existing_centroids(db)
    engine = get_categorizer()
    result = engine.categorize_single(
        text,
        filename=document.original_filename,
        existing_centroids=centroids or None,
    )

    existing = await db.scalar(
        select(DocumentCategorization).where(
            DocumentCategorization.document_id == document.id
        )
    )
    if existing is None:
        existing = DocumentCategorization(document_id=document.id)
        db.add(existing)

    existing.analysis_id = analysis_id or existing.analysis_id
    existing.insurance_category = result.insurance_category
    existing.document_type = result.document_type
    existing.confidence = result.confidence
    existing.confidence_level = result.confidence_level
    existing.cluster_id = result.cluster_index
    existing.is_outlier = result.is_outlier
    existing.review_required = result.review_required
    existing.reviewed_by_user = False
    existing.top_keywords_json = json.dumps(result.top_keywords)
    existing.category_scores_json = json.dumps(result.category_scores)
    existing.type_scores_json = json.dumps(result.type_scores)
    existing.embedding_json = json.dumps(result.embedding)
    existing.embedding_backend = result.embedding_backend
    existing.cluster_method = result.cluster_method
    existing.explanation = result.explanation

    # Keep Document.document_type in sync with the detected type.
    document.document_type = result.document_type
    await db.flush()
    logger.info(
        "categorization.done doc=%s category=%s type=%s conf=%.2f level=%s review=%s",
        document.id,
        result.insurance_category,
        result.document_type,
        result.confidence,
        result.confidence_level,
        result.review_required,
    )
    return existing


async def review_categorization(
    db: AsyncSession,
    *,
    document_id: str,
    insurance_category: str,
    document_type: str | None = None,
) -> DocumentCategorization | None:
    """Allow user review/confirmation of an uncertain or misclassified document."""
    record = await db.scalar(
        select(DocumentCategorization).where(
            DocumentCategorization.document_id == document_id
        )
    )
    if record is None:
        return None
    if insurance_category in ALL_CATEGORY_NAMES:
        record.insurance_category = insurance_category
    else:
        record.insurance_category = insurance_category
    if document_type:
        record.document_type = document_type
    record.review_required = False
    record.reviewed_by_user = True
    record.explanation = (
        f"Confirmed by user review as '{record.insurance_category}'."
    )
    await db.flush()
    return record


async def recluster_all_documents(
    db: AsyncSession,
    *,
    owner_id: str,
    min_cluster_size: int = 2,
) -> tuple[int, int, str, str, list[DocumentCluster]]:
    """Run incremental HDBSCAN re-clustering across all of an owner's documents."""
    docs = list(
        (
            await db.scalars(
                select(Document).where(
                    Document.owner_id == owner_id,
                    Document.deleted_at.is_(None),
                )
            )
        ).all()
    )
    if not docs:
        return 0, 0, "none", "none", []

    texts: list[str] = []
    filenames: list[str] = []
    for doc in docs:
        texts.append(await _get_document_text(db, doc.id))
        filenames.append(doc.original_filename)

    engine = get_categorizer()
    results, summaries, cluster_out = engine.cluster_and_categorize(
        texts, filenames=filenames, min_cluster_size=min_cluster_size
    )

    # Replace stored cluster summaries.
    await db.execute(delete(DocumentCluster))
    cluster_rows: list[DocumentCluster] = []
    for summary in summaries:
        row = DocumentCluster(
            cluster_index=summary.cluster_index,
            label=summary.label,
            top_keywords_json=json.dumps(summary.top_keywords),
            centroid_json=json.dumps(summary.centroid),
            document_count=summary.document_count,
            avg_similarity=summary.avg_similarity,
            is_new_category=summary.is_new_category,
        )
        db.add(row)
        cluster_rows.append(row)

    # Update document categorizations (preserving user-reviewed overrides).
    for doc, res in zip(docs, results):
        existing = await db.scalar(
            select(DocumentCategorization).where(
                DocumentCategorization.document_id == doc.id
            )
        )
        if existing is None:
            existing = DocumentCategorization(document_id=doc.id)
            db.add(existing)
        if not existing.reviewed_by_user:
            existing.insurance_category = res.insurance_category
            existing.document_type = res.document_type
            existing.confidence = res.confidence
            existing.confidence_level = res.confidence_level
            existing.review_required = res.review_required
            existing.explanation = res.explanation
        existing.cluster_id = res.cluster_index
        existing.is_outlier = res.is_outlier
        existing.top_keywords_json = json.dumps(res.top_keywords)
        existing.category_scores_json = json.dumps(res.category_scores)
        existing.type_scores_json = json.dumps(res.type_scores)
        existing.embedding_json = json.dumps(res.embedding)
        existing.embedding_backend = res.embedding_backend
        existing.cluster_method = res.cluster_method

    await db.flush()
    return (
        len(docs),
        cluster_out.n_clusters,
        cluster_out.method,
        cluster_out.reduction_method,
        cluster_rows,
    )


def serialize_categorization(record: DocumentCategorization) -> dict:
    return {
        "document_id": record.document_id,
        "analysis_id": record.analysis_id,
        "insurance_category": record.insurance_category,
        "document_type": record.document_type,
        "confidence": record.confidence,
        "confidence_level": record.confidence_level,
        "cluster_id": record.cluster_id,
        "is_outlier": record.is_outlier,
        "review_required": record.review_required,
        "reviewed_by_user": record.reviewed_by_user,
        "top_keywords": json.loads(record.top_keywords_json or "[]"),
        "category_scores": json.loads(record.category_scores_json or "{}"),
        "type_scores": json.loads(record.type_scores_json or "{}"),
        "embedding_backend": record.embedding_backend,
        "cluster_method": record.cluster_method,
        "explanation": record.explanation,
        "updated_at": record.updated_at,
    }


def serialize_cluster(row: DocumentCluster) -> dict:
    return {
        "cluster_index": row.cluster_index,
        "label": row.label,
        "top_keywords": json.loads(row.top_keywords_json or "[]"),
        "document_count": row.document_count,
        "avg_similarity": row.avg_similarity,
        "is_new_category": row.is_new_category,
        "updated_at": row.updated_at,
    }
