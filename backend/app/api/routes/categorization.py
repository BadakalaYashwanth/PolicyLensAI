"""API routes for Unsupervised ML Document Categorization & Clustering."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database.models.document_categorization import (
    DocumentCategorization,
    DocumentCluster,
)
from app.database.models.user import User
from app.database.session import get_db
from app.schemas.categorization import (
    CategorizationReviewRequest,
    DocumentCategorizationOut,
    DocumentClusterOut,
    ReclusterResponse,
)
from app.services import categorization_service, document_service

router = APIRouter(tags=["categorization"])


@router.get(
    "/documents/{document_id}/categorization",
    response_model=DocumentCategorizationOut,
)
async def get_document_categorization(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    record = await db.scalar(
        select(DocumentCategorization).where(
            DocumentCategorization.document_id == document.id
        )
    )
    if record is None:
        # Run on-demand if not yet categorized.
        record = await categorization_service.categorize_document(db, document=document)
        await db.commit()
        await db.refresh(record)
    return DocumentCategorizationOut(
        **categorization_service.serialize_categorization(record)
    )


@router.post(
    "/documents/{document_id}/categorization/run",
    response_model=DocumentCategorizationOut,
)
async def run_document_categorization(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    record = await categorization_service.categorize_document(db, document=document)
    await db.commit()
    await db.refresh(record)
    return DocumentCategorizationOut(
        **categorization_service.serialize_categorization(record)
    )


@router.post(
    "/documents/{document_id}/categorization/review",
    response_model=DocumentCategorizationOut,
)
async def review_document_categorization(
    document_id: str,
    payload: CategorizationReviewRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    record = await categorization_service.review_categorization(
        db,
        document_id=document.id,
        insurance_category=payload.insurance_category,
        document_type=payload.document_type,
    )
    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Categorization not found for this document.",
        )
    await db.commit()
    await db.refresh(record)
    return DocumentCategorizationOut(
        **categorization_service.serialize_categorization(record)
    )


@router.get("/categorization/clusters", response_model=list[DocumentClusterOut])
async def list_clusters(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = list(
        (
            await db.scalars(
                select(DocumentCluster).order_by(DocumentCluster.cluster_index.asc())
            )
        ).all()
    )
    return [
        DocumentClusterOut(**categorization_service.serialize_cluster(r)) for r in rows
    ]


@router.post("/categorization/recluster", response_model=ReclusterResponse)
async def recluster_documents(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    (
        docs_processed,
        clusters_discovered,
        method,
        reduction_method,
        cluster_rows,
    ) = await categorization_service.recluster_all_documents(
        db, owner_id=current_user.id
    )
    await db.commit()
    return ReclusterResponse(
        documents_processed=docs_processed,
        clusters_discovered=clusters_discovered,
        method=method,
        reduction_method=reduction_method,
        clusters=[
            DocumentClusterOut(**categorization_service.serialize_cluster(r))
            for r in cluster_rows
        ],
    )
