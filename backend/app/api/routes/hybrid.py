"""Step 6 hybrid-engine endpoints (mounted under /analyses and /documents).

Ownership is enforced through the owning Analysis row (owner_id) or the
document owner check, consistent with Steps 3–5.
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database.models.analysis_conflict import AnalysisConflict
from app.database.models.insurance_finding import InsuranceFinding
from app.database.models.rule_execution import RuleExecution
from app.database.models.user import User
from app.database.session import get_db
from app.schemas.hybrid import (
    ConflictsResponse,
    ConflictOut,
    EvidenceListResponse,
    EvidenceRefOut,
    FindingsResponse,
    FindingOut,
    HybridStatusOut,
    PolicyOverviewOut,
    PolicySummaryOut,
    SummaryFindingOut,
)
from app.services import analysis_service

router = APIRouter(tags=["hybrid-analysis"])

_RESTRICTION_CATEGORIES = {
    "exclusion", "waiting_period", "co_payment", "deductible",
    "room_rent_limit", "sub_limit", "claim_condition", "limitation",
}


def _finding_out(r: InsuranceFinding) -> FindingOut:
    return FindingOut(
        id=r.id,
        category=r.category,
        title=r.title,
        summary=r.summary,
        detailed_explanation=r.detailed_explanation,
        explanation_method=r.explanation_method,
        extracted_value=r.extracted_value,
        original_clause_text=r.original_clause_text,
        supporting_excerpt=r.supporting_excerpt,
        evidence=[EvidenceRefOut(**e) for e in r.evidence],
        page_number=r.page_number,
        clause_id=r.clause_id,
        rule_id=r.rule_id,
        ml_prediction=r.ml_prediction,
        model_version=r.model_version,
        evidence_status=r.evidence_status,
        validation_status=r.validation_status,
        confidence_metadata=r.confidence_metadata,
        requires_review=bool(r.requires_review),
        created_at=r.created_at.isoformat() if r.created_at else None,
    )


@router.get("/analyses/{analysis_id}/status", response_model=HybridStatusOut)
async def get_hybrid_status(
    analysis_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    analysis = await analysis_service.get_owned_analysis(
        db, analysis_id=analysis_id, owner_id=current_user.id
    )

    async def _count(model, *conds) -> int:
        stmt = select(func.count()).select_from(model).where(
            model.analysis_id == analysis.id, *conds
        )
        return int(await db.scalar(stmt) or 0)

    return HybridStatusOut(
        analysis_id=analysis.id,
        document_id=analysis.document_id,
        hybrid_status=analysis.hybrid_status,
        ml_status=analysis.ml_status,
        extraction_status=analysis.extraction_status,
        findings_count=await _count(InsuranceFinding),
        rule_executions_count=await _count(RuleExecution),
        conflicts_count=await _count(AnalysisConflict),
        review_required_count=await _count(InsuranceFinding, InsuranceFinding.requires_review.is_(True)),
        unsupported_count=await _count(InsuranceFinding, InsuranceFinding.validation_status == "unsupported"),
    )


@router.get("/analyses/{analysis_id}/findings", response_model=FindingsResponse)
async def get_findings(
    analysis_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    category: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    analysis = await analysis_service.get_owned_analysis(
        db, analysis_id=analysis_id, owner_id=current_user.id
    )
    stmt = select(InsuranceFinding).where(InsuranceFinding.analysis_id == analysis.id)
    if category:
        stmt = stmt.where(InsuranceFinding.category == category)
    total = int(
        await db.scalar(
            select(func.count()).select_from(InsuranceFinding).where(
                InsuranceFinding.analysis_id == analysis.id,
                *([InsuranceFinding.category == category] if category else []),
            )
        )
        or 0
    )
    rows = await db.scalars(
        stmt.order_by(InsuranceFinding.category.asc(), InsuranceFinding.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return FindingsResponse(
        analysis_id=analysis.id,
        document_id=analysis.document_id,
        hybrid_status=analysis.hybrid_status,
        items=[_finding_out(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/analyses/{analysis_id}/evidence", response_model=EvidenceListResponse)
async def get_evidence(
    analysis_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    analysis = await analysis_service.get_owned_analysis(
        db, analysis_id=analysis_id, owner_id=current_user.id
    )
    rows = await db.scalars(
        select(InsuranceFinding)
        .where(InsuranceFinding.analysis_id == analysis.id)
        .order_by(InsuranceFinding.id.asc())
    )
    flat: list[EvidenceRefOut] = []
    seen: set[tuple] = set()
    for r in rows:
        refs = r.evidence or (
            [{"clause_id": r.clause_id, "page_number": r.page_number, "excerpt": r.supporting_excerpt}]
            if r.supporting_excerpt
            else []
        )
        for e in refs:
            key = (e.get("clause_id"), e.get("page_number"), (e.get("excerpt") or "")[:80])
            if key in seen:
                continue
            seen.add(key)
            flat.append(EvidenceRefOut(**e))
    start = (page - 1) * page_size
    return EvidenceListResponse(
        analysis_id=analysis.id,
        items=flat[start:start + page_size],
        total=len(flat),
        page=page,
        page_size=page_size,
    )


@router.get("/analyses/{analysis_id}/conflicts", response_model=ConflictsResponse)
async def get_conflicts(
    analysis_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    analysis = await analysis_service.get_owned_analysis(
        db, analysis_id=analysis_id, owner_id=current_user.id
    )
    rows = await db.scalars(
        select(AnalysisConflict)
        .where(AnalysisConflict.analysis_id == analysis.id)
        .order_by(AnalysisConflict.severity.asc(), AnalysisConflict.id.asc())
    )
    items = [
        ConflictOut(
            id=r.id,
            conflict_type=r.conflict_type,
            severity=r.severity,
            description=r.description,
            related_evidence=[EvidenceRefOut(**e) for e in r.related_evidence],
            resolution_status=r.resolution_status,
            requires_review=bool(r.requires_review),
            created_at=r.created_at.isoformat() if r.created_at else None,
        )
        for r in rows
    ]
    return ConflictsResponse(analysis_id=analysis.id, items=items, total=len(items))


@router.get("/analyses/{analysis_id}/summary", response_model=PolicySummaryOut)
async def get_summary(
    analysis_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from app.database.models.extracted_field import ExtractedField

    analysis = await analysis_service.get_owned_analysis(
        db, analysis_id=analysis_id, owner_id=current_user.id
    )
    fields = {
        f.field_name: f.value
        for f in await db.scalars(
            select(ExtractedField).where(ExtractedField.analysis_id == analysis.id)
        )
    }
    findings = list(
        (
            await db.scalars(
                select(InsuranceFinding).where(InsuranceFinding.analysis_id == analysis.id)
            )
        ).all()
    )

    def _s(r: InsuranceFinding) -> SummaryFindingOut:
        return SummaryFindingOut(
            category=r.category,
            title=r.title,
            extracted_value=r.extracted_value,
            page_number=r.page_number,
            validation_status=r.validation_status,
        )

    conflicts_count = int(
        await db.scalar(
            select(func.count()).select_from(AnalysisConflict).where(
                AnalysisConflict.analysis_id == analysis.id
            )
        )
        or 0
    )
    return PolicySummaryOut(
        analysis_id=analysis.id,
        document_id=analysis.document_id,
        hybrid_status=analysis.hybrid_status,
        overview=PolicyOverviewOut(
            insurer=fields.get("insurer"),
            policy_name=fields.get("policy_name"),
            policy_type=fields.get("policy_type"),
            sum_insured=fields.get("sum_insured"),
            premium=fields.get("premium_amount") or fields.get("premium"),
            policy_period=fields.get("policy_period"),
        ),
        coverage=[_s(r) for r in findings if r.category in ("coverage", "benefit")],
        restrictions=[_s(r) for r in findings if r.category in _RESTRICTION_CATEGORIES],
        information_gaps=[_s(r) for r in findings if r.category == "missing_information"],
        conflicts_count=conflicts_count,
        findings_count=len(findings),
        review_required_count=sum(1 for r in findings if r.requires_review),
    )
