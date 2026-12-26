"""Analysis service: initiate analyses, build status/result payloads."""

import logging

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ApiError, not_found
from app.database.models.analysis import Analysis
from app.database.models.analysis_job import AnalysisJob
from app.database.models.document import Document
from app.database.models.finding import AnalysisFinding
from app.database.models.report import Report
from app.schemas.analysis import (
    AnalysisResultOut,
    FindingOut,
    PolicyOverviewOut,
)
from app.services import document_service
from app.services.job_service import empty_overview

logger = logging.getLogger("policylens.analysis")

_ELIGIBLE_STATUSES = ("uploaded", "completed", "failed", "review_required")


async def initiate_analysis(
    db: AsyncSession, *, document: Document
) -> tuple[Analysis, AnalysisJob]:
    """Create Analysis + Job rows and move the document to `queued`."""
    if document.processing_status not in _ELIGIBLE_STATUSES:
        raise ApiError(
            409,
            "analysis_not_eligible",
            "This document already has an analysis in progress.",
        )
    analysis = Analysis(
        document_id=document.id,
        owner_id=document.owner_id,
        analysis_status="queued",
        overview=empty_overview(),
    )
    db.add(analysis)
    await db.flush()
    job = AnalysisJob(analysis_id=analysis.id, owner_id=document.owner_id)
    db.add(job)
    document.processing_status = "queued"
    await db.flush()
    logger.info(
        "analysis.queued document=%s analysis=%s job=%s",
        document.id,
        analysis.id,
        job.id,
    )
    return analysis, job


async def get_owned_analysis(
    db: AsyncSession, *, analysis_id: str, owner_id: str
) -> Analysis:
    analysis = await db.scalar(
        select(Analysis).where(
            Analysis.id == analysis_id, Analysis.owner_id == owner_id
        )
    )
    if analysis is None:
        raise not_found("Analysis")
    return analysis


async def get_latest_analysis(
    db: AsyncSession, *, document_id: str, owner_id: str
) -> Analysis | None:
    return await db.scalar(
        select(Analysis)
        .where(Analysis.document_id == document_id, Analysis.owner_id == owner_id)
        .order_by(Analysis.created_at.desc())
    )


async def get_latest_job(
    db: AsyncSession, *, analysis_id: str
) -> AnalysisJob | None:
    return await db.scalar(
        select(AnalysisJob)
        .where(AnalysisJob.analysis_id == analysis_id)
        .order_by(AnalysisJob.created_at.desc())
    )


async def build_status_payload(
    db: AsyncSession, *, document: Document
) -> dict:
    analysis = await get_latest_analysis(
        db, document_id=document.id, owner_id=document.owner_id
    )
    job = None
    if analysis is not None:
        job = await get_latest_job(db, analysis_id=analysis.id)
    from app.services.document_processing.pipeline import latest_stage

    stage = await latest_stage(db, analysis.id if analysis else None)
    return {
        "document_id": document.id,
        "filename": document.original_filename,
        "document_status": document.processing_status,
        "analysis_status": analysis.analysis_status if analysis else None,
        "job_status": job.job_status if job else None,
        "error_code": (analysis.error_code if analysis else None)
        or (job.error_code if job else None),
        "error_message": (analysis.error_message if analysis else None)
        or (job.error_message if job else None),
        "uploaded_at": document.uploaded_at,
        "updated_at": document.updated_at,
        "processing_stage": stage,
        "extraction_status": analysis.extraction_status if analysis else None,
        "analysis_id": analysis.id if analysis else None,
        "ml_status": analysis.ml_status if analysis else None,
        "hybrid_status": analysis.hybrid_status if analysis else None,
    }


def _finding_out(f: AnalysisFinding, language: str = "en") -> FindingOut:
    # Step 14: localized twins are presentation-only; the original
    # title/explanation/excerpt below are never altered.
    from app.services.translation_service import (
        localize_free_text_sync,
        localize_question,
        localize_title,
    )

    translated_title: str | None = None
    translated_explanation: str | None = None
    translation_status: str | None = None
    if language != "en":
        translated_title = localize_title(language, f.title or "")
        extra = f.extra if isinstance(f.extra, dict) else {}
        q_kind = extra.get("question_kind") if f.kind == "question" else None
        if q_kind:
            related = extra.get("related_condition") or f.title or ""
            translated_explanation = localize_question(
                q_kind, language, localize_title(language, str(related)),
                extra.get("question_value"),
            )
        else:
            translated_explanation = localize_free_text_sync(f.explanation or "", language)
        # Status reflects the explanation (the substantive text); a
        # localized title alone does not make an English body "translated".
        changed = (translated_explanation or "") != (f.explanation or "")
        translation_status = "deterministic_template" if changed else "fallback_english"
    return FindingOut(
        id=f.id,
        kind=f.kind,
        category=f.category,
        title=f.title,
        explanation=f.explanation,
        translated_title=translated_title,
        translated_explanation=translated_explanation,
        translation_status=translation_status,
        importance=f.importance,
        supporting_excerpt=f.supporting_excerpt,
        page_number=f.page_number,
        clause_reference=f.clause_reference,
        confidence=f.confidence,
        evidence_status=f.evidence_status,
        extra=f.extra,
    )


async def build_result(
    db: AsyncSession, *, analysis: Analysis, language: str = "en"
) -> AnalysisResultOut:
    from app.services.translation_service import localize_overview, validate_language

    language = validate_language(language)
    findings = list(
        await db.scalars(
            select(AnalysisFinding)
            .where(AnalysisFinding.analysis_id == analysis.id)
            .order_by(AnalysisFinding.created_at.asc())
        )
    )
    overview = PolicyOverviewOut(
        **localize_overview({**(empty_overview()), **(analysis.overview or {})}, language)
    )
    pro_outs = [_finding_out(f, language) for f in findings if f.kind == "pro"]
    con_outs = [_finding_out(f, language) for f in findings if f.kind == "con"]
    question_outs = [_finding_out(f, language) for f in findings if f.kind == "question"]
    if language == "en":
        overall_status = "source"
    elif any(
        o.translation_status == "fallback_english"
        for o in (*pro_outs, *con_outs, *question_outs)
    ):
        overall_status = "fallback_english"
    elif any(
        o.translation_status == "deterministic_template"
        for o in (*pro_outs, *con_outs, *question_outs)
    ):
        overall_status = "deterministic_template"
    else:
        overall_status = "source"
    return AnalysisResultOut(
        analysis_id=analysis.id,
        document_id=analysis.document_id,
        status=analysis.analysis_status,
        overview=overview,
        pros=pro_outs,
        cons=con_outs,
        questions=question_outs,
        language=language,
        translation_status=overall_status,
        # Step 4: pending until extraction completes (review_required means
        # content exists from native pages but some pages need OCR review).
        pipeline_pending=analysis.extraction_status
        not in ("completed", "review_required"),
    )


async def list_history(
    db: AsyncSession, *, owner_id: str
) -> list[dict]:
    rows = await db.execute(
        select(Analysis, Document)
        .join(Document, Document.id == Analysis.document_id)
        .where(Analysis.owner_id == owner_id)
        .order_by(Analysis.created_at.desc())
    )
    items: list[dict] = []
    for analysis, document in rows.all():
        has_report = (
            await db.scalar(
                select(Report.id).where(Report.analysis_id == analysis.id)
            )
        ) is not None
        items.append(
            {
                "id": analysis.id,
                "document_id": document.id,
                "document_name": document.original_filename,
                "analysis_date": analysis.created_at,
                "status": analysis.analysis_status,
                "report_available": has_report,
            }
        )
    return items


# Re-exported for route handlers
get_document = document_service.get_owned_document
