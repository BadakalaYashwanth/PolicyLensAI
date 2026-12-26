"""Step 7 endpoints: pros / cons / questions / overview / finding detail /
evidence / feedback (mounted under /analyses/{id}/…).

Presentation rows are AnalysisFinding rows built by the Step 7 builder
during the hybrid run; GET endpoints lazily build for attempts completed
before this step existed. All endpoints owner-scoped via the Analysis row.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.exceptions import ApiError, not_found
from app.database.models.document import Document
from app.database.models.finding import AnalysisFinding
from app.database.models.finding_feedback import FindingFeedback
from app.database.models.insurance_finding import InsuranceFinding
from app.database.models.user import User
from app.database.session import get_db
from app.schemas.analysis import FindingOut, PolicyOverviewOut
from app.schemas.presentation import (
    FeedbackCreate,
    FeedbackOut,
    FindingEvidenceOut,
    PresentationListResponse,
)
from app.services import analysis_service
from app.services.presentation import build_presentation

router = APIRouter(tags=["presentation"])


def _out(f: AnalysisFinding) -> FindingOut:
    return FindingOut(
        id=f.id, kind=f.kind, category=f.category, title=f.title,
        explanation=f.explanation, importance=f.importance,
        supporting_excerpt=f.supporting_excerpt, page_number=f.page_number,
        clause_reference=f.clause_reference, confidence=f.confidence,
        evidence_status=f.evidence_status, extra=f.extra,
    )


async def _ensure_built(db, analysis):
    """Build presentation rows for a completed hybrid attempt if absent."""
    if analysis.hybrid_status != "completed":
        return
    count = await db.scalar(
        select(func.count()).select_from(AnalysisFinding).where(
            AnalysisFinding.analysis_id == analysis.id
        )
    )
    if not count:
        document = await db.get(Document, analysis.document_id)
        if document is not None:
            await build_presentation(db, document=document, analysis=analysis)


async def _list_kind(db, analysis, kind, page, page_size):
    await _ensure_built(db, analysis)
    stmt = (
        select(AnalysisFinding)
        .where(AnalysisFinding.analysis_id == analysis.id, AnalysisFinding.kind == kind)
        .order_by(AnalysisFinding.page_number.asc().nulls_last(), AnalysisFinding.id.asc())
    )
    total = int(
        await db.scalar(
            select(func.count()).select_from(AnalysisFinding).where(
                AnalysisFinding.analysis_id == analysis.id, AnalysisFinding.kind == kind
            )
        )
        or 0
    )
    rows = await db.scalars(stmt.offset((page - 1) * page_size).limit(page_size))
    return PresentationListResponse(
        analysis_id=analysis.id,
        items=[_out(r).model_dump() for r in rows],
        total=total, page=page, page_size=page_size,
    )


@router.get("/analyses/{analysis_id}/pros", response_model=PresentationListResponse)
async def get_pros(
    analysis_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    analysis = await analysis_service.get_owned_analysis(db, analysis_id=analysis_id, owner_id=current_user.id)
    return await _list_kind(db, analysis, "pro", page, page_size)


@router.get("/analyses/{analysis_id}/cons", response_model=PresentationListResponse)
async def get_cons(
    analysis_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    analysis = await analysis_service.get_owned_analysis(db, analysis_id=analysis_id, owner_id=current_user.id)
    return await _list_kind(db, analysis, "con", page, page_size)


@router.get("/analyses/{analysis_id}/questions", response_model=PresentationListResponse)
async def get_questions(
    analysis_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    analysis = await analysis_service.get_owned_analysis(db, analysis_id=analysis_id, owner_id=current_user.id)
    return await _list_kind(db, analysis, "question", page, page_size)


@router.get("/analyses/{analysis_id}/overview", response_model=PolicyOverviewOut)
async def get_overview(
    analysis_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    analysis = await analysis_service.get_owned_analysis(db, analysis_id=analysis_id, owner_id=current_user.id)
    from app.services.job_service import empty_overview

    return PolicyOverviewOut(**(analysis.overview or empty_overview()))


async def _owned_presentation_finding(db, analysis, finding_id) -> AnalysisFinding:
    f = await db.scalar(
        select(AnalysisFinding).where(
            AnalysisFinding.id == finding_id,
            AnalysisFinding.analysis_id == analysis.id,
        )
    )
    if f is None:
        raise not_found("Finding")
    return f


@router.get("/analyses/{analysis_id}/findings/{finding_id}", response_model=FindingOut)
async def get_presentation_finding(
    analysis_id: str,
    finding_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    analysis = await analysis_service.get_owned_analysis(db, analysis_id=analysis_id, owner_id=current_user.id)
    await _ensure_built(db, analysis)
    f = await _owned_presentation_finding(db, analysis, finding_id)
    return _out(f)


@router.get("/analyses/{analysis_id}/findings/{finding_id}/evidence", response_model=FindingEvidenceOut)
async def get_finding_evidence(
    analysis_id: str,
    finding_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from app.database.models.extracted_clause import ExtractedClause
    from app.database.models.extracted_section import ExtractedSection

    analysis = await analysis_service.get_owned_analysis(db, analysis_id=analysis_id, owner_id=current_user.id)
    await _ensure_built(db, analysis)
    f = await _owned_presentation_finding(db, analysis, finding_id)
    extra = f.extra or {}
    insurance_id = extra.get("insurance_finding_id")
    original_text = None
    section_title = None
    evidence_refs = extra.get("evidence", [])
    insurance = await db.get(InsuranceFinding, insurance_id) if insurance_id else None
    if insurance is not None:
        original_text = insurance.original_clause_text
        if insurance.evidence:
            evidence_refs = insurance.evidence
    clause_id = f.clause_reference
    if clause_id:
        clause = await db.get(ExtractedClause, clause_id)
        if clause is not None and clause.section_id:
            section = await db.get(ExtractedSection, clause.section_id)
            if section is not None:
                section_title = section.title
    return FindingEvidenceOut(
        finding_id=f.id,
        analysis_id=analysis.id,
        kind=f.kind,
        title=f.title,
        category=f.category,
        page_number=f.page_number,
        clause_id=clause_id,
        section_title=section_title,
        supporting_excerpt=f.supporting_excerpt,
        original_clause_text=original_text,
        evidence_status=f.evidence_status,
        validation_status=extra.get("validation_status"),
        priority=extra.get("priority"),
        evidence=evidence_refs,
    )


@router.post(
    "/analyses/{analysis_id}/findings/{finding_id}/feedback",
    response_model=FeedbackOut,
    status_code=201,
)
async def submit_feedback(
    analysis_id: str,
    finding_id: str,
    payload: FeedbackCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    analysis = await analysis_service.get_owned_analysis(db, analysis_id=analysis_id, owner_id=current_user.id)
    await _ensure_built(db, analysis)
    f = await _owned_presentation_finding(db, analysis, finding_id)
    if payload.comment is not None and not payload.comment.strip():
        payload.comment = None
    fb = FindingFeedback(
        analysis_id=analysis.id,
        finding_id=f.id,
        user_id=current_user.id,
        feedback_type=payload.feedback_type,
        comment=payload.comment,
    )
    db.add(fb)
    await db.flush()
    return FeedbackOut(
        id=fb.id, analysis_id=fb.analysis_id, finding_id=fb.finding_id,
        feedback_type=fb.feedback_type, comment=fb.comment,
        created_at=fb.created_at.isoformat() if fb.created_at else None,
    )


@router.get("/analyses/{analysis_id}/findings/{finding_id}/feedback", response_model=list[FeedbackOut])
async def list_feedback(
    analysis_id: str,
    finding_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    analysis = await analysis_service.get_owned_analysis(db, analysis_id=analysis_id, owner_id=current_user.id)
    f = await _owned_presentation_finding(db, analysis, finding_id)
    rows = await db.scalars(
        select(FindingFeedback)
        .where(FindingFeedback.finding_id == f.id)
        .order_by(FindingFeedback.created_at.asc())
    )
    return [
        FeedbackOut(
            id=r.id, analysis_id=r.analysis_id, finding_id=r.finding_id,
            feedback_type=r.feedback_type, comment=r.comment,
            created_at=r.created_at.isoformat() if r.created_at else None,
        )
        for r in rows
    ]
