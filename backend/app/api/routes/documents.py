"""Document endpoints: upload, list, detail, status, analyse, result, ask stub."""

from fastapi import APIRouter, BackgroundTasks, Depends, File, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.exceptions import ApiError, not_found
from app.core.config import get_settings
from app.database.models.document import PROCESSING_STATUSES
from app.database.models.user import User
from app.database.session import get_db
from app.schemas.analysis import AnalyseResponse, AnalysisResultOut
from app.schemas.document import (
    DocumentListResponse,
    DocumentPublic,
    DocumentStatusResponse,
    DocumentUploadResponse,
)
from app.schemas.extracted_document import (
    ExtractedClauseOut,
    ExtractedFieldOut,
    ExtractedSectionOut,
    ExtractedTableOut,
    ExtractedTextResponse,
    ProcessingLogOut,
    ProcessingStatusDetail,
    ReprocessResponse,
)
from app.schemas.hybrid import RunAnalysisResponse
from app.schemas.report import ReportLegacyGenerateRequest
from app.schemas.ml_results import (
    ClausePredictionListResponse,
    ExtractedEntitiesResponse,
    MLResultsResponse,
    RunMLAnalysisResponse,
)
from app.services import analysis_service, document_service, report_service
from app.services.job_service import process_analysis_job

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/upload", response_model=DocumentUploadResponse, status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    settings = get_settings()
    if file.size is not None and file.size > settings.max_upload_bytes:
        raise ApiError(
            413, "file_too_large",
            f"The file exceeds the maximum allowed size of {settings.max_upload_mb} MB.",
        )
    # Bounded read: never pull an unbounded upload fully into memory before
    # validation (size/signature checks in the service remain authoritative).
    data = await file.read(settings.max_upload_bytes + 1)
    document = await document_service.create_document(
        db,
        owner_id=current_user.id,
        filename=file.filename or "",
        content_type=file.content_type,
        data=data,
    )
    return DocumentUploadResponse(
        document_id=document.id,
        filename=document.original_filename,
        status=document.processing_status,
        message="Document uploaded successfully",
    )


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = Query(None),
    search: str | None = Query(None),
    sort: str = Query("desc", pattern="^(asc|desc)$"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if status is not None and status not in PROCESSING_STATUSES:
        raise ApiError(422, "validation_error", "Unknown document status filter.")
    items, total = await document_service.list_documents(
        db,
        owner_id=current_user.id,
        page=page,
        page_size=page_size,
        status=status,
        search=search,
        sort=sort,
    )
    return DocumentListResponse(
        items=[DocumentPublic.model_validate(d) for d in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{document_id}", response_model=DocumentPublic)
async def get_document(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    return DocumentPublic.model_validate(document)


@router.get("/{document_id}/status", response_model=DocumentStatusResponse)
async def get_document_status(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    payload = await analysis_service.build_status_payload(db, document=document)
    return DocumentStatusResponse(**payload)


@router.post("/{document_id}/analyse", response_model=AnalyseResponse, status_code=202)
async def analyse_document(
    document_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    analysis, job = await analysis_service.initiate_analysis(db, document=document)
    # Commit BEFORE scheduling: the background task opens a fresh session
    # and must see the queued rows. (Newer FastAPI/Starlette run background
    # tasks before the yield-dependency commit in get_db.)
    await db.commit()
    background_tasks.add_task(process_analysis_job, analysis.id, job.id)
    return AnalyseResponse(
        document_id=document.id,
        analysis_id=analysis.id,
        job_id=job.id,
        status=job.job_status,
        message="Analysis job queued",
    )


@router.get("/{document_id}/analysis", response_model=AnalysisResultOut)
async def get_document_analysis(
    document_id: str,
    language: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    analysis = await analysis_service.get_latest_analysis(
        db, document_id=document.id, owner_id=current_user.id
    )
    if analysis is None:
        raise not_found("Analysis")
    from app.services.translation_service import validate_language

    # Step 14: explicit ?language= wins; otherwise the saved preference.
    # The code is backend-validated here — never trusted from the client.
    effective = validate_language(language or getattr(current_user, "preferred_language", None))
    return await analysis_service.build_result(db, analysis=analysis, language=effective)


# --- Step 4 extraction endpoints (all ownership-checked) ---------------------


async def _latest_analysis_or_404(db, document):
    analysis = await analysis_service.get_latest_analysis(
        db, document_id=document.id, owner_id=document.owner_id
    )
    if analysis is None:
        raise not_found("Analysis")
    return analysis


@router.get("/{document_id}/processing-status", response_model=ProcessingStatusDetail)
async def get_processing_status_detail(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from sqlalchemy import select

    from app.database.models.processing_log import ProcessingLog

    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    payload = await analysis_service.build_status_payload(db, document=document)
    analysis = await analysis_service.get_latest_analysis(
        db, document_id=document.id, owner_id=current_user.id
    )
    logs: list[ProcessingLogOut] = []
    if analysis is not None:
        rows = await db.scalars(
            select(ProcessingLog)
            .where(ProcessingLog.analysis_id == analysis.id)
            .order_by(ProcessingLog.created_at.asc())
        )
        logs = [ProcessingLogOut.model_validate(r) for r in rows]
    return ProcessingStatusDetail(
        document_id=payload["document_id"],
        document_status=payload["document_status"],
        analysis_status=payload["analysis_status"],
        job_status=payload["job_status"],
        extraction_status=payload.get("extraction_status"),
        analysis_id=payload.get("analysis_id"),
        ml_status=payload.get("ml_status"),
        hybrid_status=payload.get("hybrid_status"),
        processing_stage=payload.get("processing_stage"),
        error_code=payload["error_code"],
        error_message=payload["error_message"],
        logs=logs,
    )


@router.get("/{document_id}/pages", response_model=ExtractedTextResponse)
async def get_document_pages(
    document_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from sqlalchemy import func, select

    from app.database.models.extracted_page import ExtractedPage
    from app.schemas.extracted_document import ExtractedPageOut

    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    analysis = await _latest_analysis_or_404(db, document)
    base = select(ExtractedPage).where(ExtractedPage.analysis_id == analysis.id)
    total = await db.scalar(
        select(func.count()).select_from(ExtractedPage).where(
            ExtractedPage.analysis_id == analysis.id
        )
    )
    rows = await db.scalars(
        base.order_by(ExtractedPage.page_number.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return ExtractedTextResponse(
        document_id=document.id,
        pages=[ExtractedPageOut.model_validate(r) for r in rows],
        total_pages=int(total or 0),
        page=page,
        page_size=page_size,
    )


@router.get("/{document_id}/extracted-text", response_model=ExtractedTextResponse)
async def get_extracted_text(
    document_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Per-page extracted text (normalized display text; originals in DB)."""
    return await get_document_pages(document_id, page, page_size, db, current_user)


@router.get("/{document_id}/sections", response_model=list[ExtractedSectionOut])
async def get_document_sections(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from sqlalchemy import select

    from app.database.models.extracted_section import ExtractedSection

    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    analysis = await _latest_analysis_or_404(db, document)
    rows = await db.scalars(
        select(ExtractedSection)
        .where(ExtractedSection.analysis_id == analysis.id)
        .order_by(ExtractedSection.start_page.asc(), ExtractedSection.id.asc())
    )
    return [ExtractedSectionOut.model_validate(r) for r in rows]


@router.get("/{document_id}/clauses", response_model=list[ExtractedClauseOut])
async def get_document_clauses(
    document_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    category: str | None = Query(None),
    section_id: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from sqlalchemy import select

    from app.database.models.extracted_clause import ExtractedClause

    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    analysis = await _latest_analysis_or_404(db, document)
    stmt = select(ExtractedClause).where(ExtractedClause.analysis_id == analysis.id)
    if category:
        stmt = stmt.where(ExtractedClause.category == category)
    if section_id:
        stmt = stmt.where(ExtractedClause.section_id == section_id)
    rows = await db.scalars(
        stmt.order_by(ExtractedClause.page_number.asc(), ExtractedClause.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return [
        ExtractedClauseOut(
            id=r.id,
            section_id=r.section_id,
            clause_number=r.clause_number,
            parent_clause_number=r.parent_clause_number,
            category=r.category,
            text=r.normalized_text,
            page_number=r.page_number,
            segmentation_method=r.segmentation_method,
        )
        for r in rows
    ]


@router.get("/{document_id}/extracted-fields", response_model=list[ExtractedFieldOut])
async def get_document_fields(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from sqlalchemy import select

    from app.database.models.extracted_field import ExtractedField

    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    analysis = await _latest_analysis_or_404(db, document)
    rows = await db.scalars(
        select(ExtractedField)
        .where(ExtractedField.analysis_id == analysis.id)
        .order_by(ExtractedField.field_name.asc(), ExtractedField.id.asc())
    )
    return [ExtractedFieldOut.model_validate(r) for r in rows]


@router.get("/{document_id}/tables", response_model=list[ExtractedTableOut])
async def get_document_tables(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from sqlalchemy import select

    from app.database.models.extracted_table import ExtractedTable

    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    analysis = await _latest_analysis_or_404(db, document)
    rows = await db.scalars(
        select(ExtractedTable)
        .where(ExtractedTable.analysis_id == analysis.id)
        .order_by(ExtractedTable.page_number.asc())
    )
    return [ExtractedTableOut.model_validate(r) for r in rows]


# --- Step 5 ML endpoints (predictions, never verified facts) ------------------


def _restriction_out(restriction: dict):
    from app.schemas.ml_results import EntityOut, RestrictionOut

    return RestrictionOut(
        is_restriction=bool(restriction.get("is_restriction", False)),
        matched_labels=list(restriction.get("matched_labels", [])),
        matched_entities=[EntityOut(**e) for e in restriction.get("matched_entities", [])],
        critical_labels=list(restriction.get("critical_labels", [])),
    )


async def _clause_text_map(db, analysis_id: str) -> dict[str, object]:
    from sqlalchemy import select

    from app.database.models.extracted_clause import ExtractedClause

    rows = await db.scalars(
        select(ExtractedClause).where(ExtractedClause.analysis_id == analysis_id)
    )
    return {r.id: r for r in rows}


@router.get("/{document_id}/ml-results", response_model=MLResultsResponse)
async def get_ml_results(
    document_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    label: str | None = Query(None),
    review_required: bool | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Combined per-clause view: original text + predicted labels/entities.

    Clearly labeled as predictions. Clauses without predictions (ML not run
    or model unavailable) are returned with empty predictions — the
    original text is always shown unchanged.
    """
    from sqlalchemy import func, select

    from app.database.models.clause_prediction import ClausePrediction
    from app.database.models.extracted_clause import ExtractedClause
    from app.schemas.ml_results import (
        ClauseMLResultOut,
        EntityOut,
        MLResultsResponse,
        PredictedLabelOut,
    )
    from ml.inference.service import get_model_metadata

    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    analysis = await _latest_analysis_or_404(db, document)
    metadata = get_model_metadata()

    clause_stmt = select(ExtractedClause).where(ExtractedClause.analysis_id == analysis.id)
    total_clauses = int(
        await db.scalar(
            select(func.count()).select_from(ExtractedClause).where(
                ExtractedClause.analysis_id == analysis.id
            )
        )
        or 0
    )
    clauses = list(
        (
            await db.scalars(
                clause_stmt.order_by(ExtractedClause.page_number.asc(), ExtractedClause.id.asc())
            )
        ).all()
    )
    predictions = list(
        (
            await db.scalars(
                select(ClausePrediction).where(ClausePrediction.analysis_id == analysis.id)
            )
        ).all()
    )
    pred_by_clause = {p.clause_id: p for p in predictions}

    items: list[ClauseMLResultOut] = []
    for clause in clauses:
        pred = pred_by_clause.get(clause.id)
        if pred is None:
            labels: list = []
            entities: list = []
            restriction = _restriction_out({})
            top_candidate = None
            review = analysis.ml_status != "completed"
            model_name = model_version = None
        else:
            labels = [PredictedLabelOut(**p) for p in pred.predicted_labels]
            entities = [EntityOut(**e) for e in pred.entities]
            restriction = _restriction_out(pred.restriction)
            top_candidate = (
                PredictedLabelOut(label=pred.top_label, probability=pred.top_probability or 0.0)
                if pred.top_label
                else None
            )
            review = bool(pred.review_required)
            model_name, model_version = pred.model_name, pred.model_version
        if label and not any(p.label == label for p in labels):
            continue
        if review_required is not None and review != review_required:
            continue
        items.append(
            ClauseMLResultOut(
                clause_id=clause.id,
                clause_number=clause.clause_number,
                page_number=clause.page_number,
                original_text=clause.original_text,
                predicted_labels=labels,
                top_candidate=top_candidate,
                entities=entities,
                restriction=restriction,
                review_required=review,
                model_name=model_name,
                model_version=model_version,
            )
        )

    start = (page - 1) * page_size
    page_items = items[start:start + page_size]
    return MLResultsResponse(
        document_id=document.id,
        analysis_id=analysis.id,
        ml_status=analysis.ml_status,
        model_available=bool(metadata.get("model_available")),
        model_name=metadata.get("model_name"),
        model_version=metadata.get("model_version"),
        review_threshold=metadata.get("review_threshold"),
        clauses=page_items,
        total_clauses=total_clauses,
        clauses_with_predictions=sum(1 for i in items if i.predicted_labels),
        clauses_review_required=sum(1 for i in items if i.review_required),
        restrictions_found=sum(1 for i in items if i.restriction.is_restriction),
        page=page,
        page_size=page_size,
    )


@router.get("/{document_id}/clause-predictions", response_model=ClausePredictionListResponse)
async def get_clause_predictions(
    document_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from sqlalchemy import func, select

    from app.database.models.clause_prediction import ClausePrediction
    from app.schemas.ml_results import ClausePredictionListResponse, ClausePredictionOut, EntityOut, PredictedLabelOut

    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    analysis = await _latest_analysis_or_404(db, document)
    base = select(ClausePrediction).where(ClausePrediction.analysis_id == analysis.id)
    total = int(
        await db.scalar(
            select(func.count()).select_from(ClausePrediction).where(
                ClausePrediction.analysis_id == analysis.id
            )
        )
        or 0
    )
    rows = await db.scalars(
        base.order_by(ClausePrediction.page_number.asc(), ClausePrediction.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [
        ClausePredictionOut(
            id=r.id,
            clause_id=r.clause_id,
            page_number=r.page_number,
            predicted_labels=[PredictedLabelOut(**p) for p in r.predicted_labels],
            entities=[EntityOut(**e) for e in r.entities],
            restriction=_restriction_out(r.restriction),
            top_label=r.top_label,
            top_probability=r.top_probability,
            review_required=bool(r.review_required),
            model_name=r.model_name,
            model_version=r.model_version,
            inference_method=r.inference_method,
        )
        for r in rows
    ]
    return ClausePredictionListResponse(
        document_id=document.id,
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        ml_status=analysis.ml_status,
        model_version=items[0].model_version if items else None,
    )


@router.get("/{document_id}/extracted-entities", response_model=ExtractedEntitiesResponse)
async def get_extracted_entities(
    document_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    entity_type: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from sqlalchemy import select

    from app.database.models.clause_prediction import ClausePrediction
    from app.schemas.ml_results import ExtractedEntitiesResponse, ExtractedEntityOut

    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    analysis = await _latest_analysis_or_404(db, document)
    rows = await db.scalars(
        select(ClausePrediction)
        .where(ClausePrediction.analysis_id == analysis.id)
        .order_by(ClausePrediction.page_number.asc(), ClausePrediction.id.asc())
    )
    flat: list[ExtractedEntityOut] = []
    for r in rows:
        for e in r.entities:
            if entity_type and e.get("type") != entity_type:
                continue
            flat.append(
                ExtractedEntityOut(
                    clause_id=r.clause_id,
                    page_number=r.page_number,
                    type=e.get("type", ""),
                    value=e.get("value", ""),
                    start=int(e.get("start", 0)),
                    end=int(e.get("end", 0)),
                )
            )
    start = (page - 1) * page_size
    return ExtractedEntitiesResponse(
        document_id=document.id,
        items=flat[start:start + page_size],
        total=len(flat),
        page=page,
        page_size=page_size,
    )


@router.post("/{document_id}/run-ml-analysis", response_model=RunMLAnalysisResponse, status_code=202)
async def run_ml_analysis_endpoint(
    document_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """(Re)run ML predictions for the latest extraction attempt."""
    from app.schemas.ml_results import RunMLAnalysisResponse
    from app.services.ml_service import run_ml_analysis_task

    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    analysis = await _latest_analysis_or_404(db, document)
    if analysis.extraction_status not in ("completed", "review_required"):
        raise ApiError(
            409,
            "extraction_not_ready",
            "Text extraction must finish before ML analysis can run.",
        )
    analysis.ml_status = "processing"
    await db.commit()
    background_tasks.add_task(run_ml_analysis_task, analysis.id, document.id)
    return RunMLAnalysisResponse(
        document_id=document.id,
        analysis_id=analysis.id,
        ml_status="processing",
        message="ML analysis started. Predictions will appear shortly.",
    )


@router.post("/{document_id}/run-analysis", response_model=RunAnalysisResponse, status_code=202)
async def run_hybrid_analysis_endpoint(
    document_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """(Re)run the Step 6 hybrid analysis for the latest extraction attempt."""
    from app.services.insurance_analysis.engine import run_hybrid_analysis_task

    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    analysis = await _latest_analysis_or_404(db, document)
    if analysis.extraction_status not in ("completed", "review_required"):
        raise ApiError(
            409,
            "extraction_not_ready",
            "Text extraction must finish before hybrid analysis can run.",
        )
    analysis.hybrid_status = "processing"
    await db.commit()
    background_tasks.add_task(run_hybrid_analysis_task, analysis.id, document.id)
    return RunAnalysisResponse(
        document_id=document.id,
        analysis_id=analysis.id,
        hybrid_status="processing",
        message="Hybrid analysis started. Findings will appear shortly.",
    )


@router.post("/{document_id}/reprocess", response_model=ReprocessResponse, status_code=202)
async def reprocess_document(
    document_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retry extraction as a new analysis attempt (prior results preserved).

    Rejected with 409 while an attempt is queued/processing, preventing
    accidental duplicate concurrent execution.
    """
    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    if document.processing_status in ("queued", "processing"):
        raise ApiError(
            409,
            "analysis_in_progress",
            "This document is already being processed. Please wait for it to finish.",
        )
    analysis, job = await analysis_service.initiate_analysis(db, document=document)
    # Commit BEFORE scheduling: the background task opens a fresh session
    # and must see the queued rows. (Newer FastAPI/Starlette run background
    # tasks before the yield-dependency commit in get_db.)
    await db.commit()
    background_tasks.add_task(process_analysis_job, analysis.id, job.id)
    return ReprocessResponse(
        document_id=document.id,
        analysis_id=analysis.id,
        job_id=job.id,
        status=job.job_status,
    )


@router.post("/{document_id}/ask")
async def ask_about_document(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Assistant Q&A arrives with RAG + LangGraph (Steps 8–9).

    Step 3 verifies ownership, then returns a safe 501 — it never fabricates
    an answer.
    """
    await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    raise ApiError(
        501,
        "assistant_not_ready",
        "The policy assistant is not connected yet. It arrives with RAG and "
        "LangGraph in Steps 8–9.",
    )


@router.post("/{document_id}/report/generate")
async def generate_report(
    document_id: str,
    payload: ReportLegacyGenerateRequest | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Legacy alias (Step 3 surface) delegating to the Step 10 report
    service: creates a new versioned report for the document's latest
    completed analysis and renders it in the background."""
    from app.schemas.report import ReportPublic as _RP

    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    report = await report_service.create_report(
        db,
        owner_id=current_user.id,
        document_id=document.id,
        analysis_id=None,
        report_type="full",
        language=(payload.language if payload else "en"),
    )
    report_service.schedule_generation(report.id)
    return _RP(
        id=report.id,
        document_id=report.document_id,
        analysis_id=report.analysis_id,
        owner_id=report.owner_id,
        status=report.status,
        report_type=report.report_type or "full",
        version=report.version or 1,
        language=report.language,
        error_message=report.error_message,
        file_size_bytes=report.file_size_bytes,
        download_available=False,
        is_stale=False,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


@router.get("/{document_id}/report")
async def get_report_for_document(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Legacy alias: latest report for the document (404 if none)."""
    from app.schemas.report import ReportPublic as _RP

    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    report = await report_service.get_latest_report(
        db, document_id=document.id, owner_id=current_user.id
    )
    if report is None:
        raise not_found("Report")
    return _RP(
        id=report.id,
        document_id=report.document_id,
        analysis_id=report.analysis_id,
        owner_id=report.owner_id,
        status=report.status,
        report_type=report.report_type or "full",
        version=report.version or 1,
        language=report.language,
        error_message=report.error_message,
        file_size_bytes=report.file_size_bytes,
        download_available=report.status == "ready" and bool(report.storage_key),
        is_stale=False,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )
