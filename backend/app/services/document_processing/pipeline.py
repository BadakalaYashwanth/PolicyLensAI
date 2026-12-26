"""PDF processing pipeline orchestrator (Step 4).

Flow: validate → extract pages (+OCR fallback) → clean → detect sections →
segment clauses → extract tables → extract fields → save → overview.
Every stage writes a ProcessingLog (safe messages only; never document text).
Extraction happens in a worker thread (PyMuPDF is synchronous/CPU-bound);
persistence uses the async session. Re-running for the same analysis first
deletes that analysis's prior extraction rows (idempotent retry), while
other analyses of the document keep their own history.
"""

import asyncio
import logging
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.database.models.analysis import Analysis
from app.database.models.document import Document
from app.database.models.extracted_clause import ExtractedClause
from app.database.models.extracted_field import ExtractedField
from app.database.models.extracted_page import ExtractedPage
from app.database.models.extracted_section import ExtractedSection
from app.database.models.extracted_table import ExtractedTable
from app.database.models.processing_log import ProcessingLog
from app.services import storage_service
from app.services.document_processing import (
    clause_segmenter,
    information_extractor,
    page_processor,
    pdf_validator,
    section_detector,
    table_extractor,
)
from app.services.document_processing.pdf_validator import PipelineError

logger = logging.getLogger("policylens.pipeline")


@dataclass
class PipelineOutcome:
    success: bool
    error_code: str | None = None
    error_message: str | None = None
    review_required: bool = False


async def _log(db, *, document, analysis, job_id, stage, status="info", message=None, page=None):
    db.add(
        ProcessingLog(
            document_id=document.id,
            analysis_id=analysis.id if analysis else None,
            job_id=job_id,
            stage=stage,
            status=status,
            message=message,
            page_number=page,
        )
    )
    await db.flush()


def _run_sync_extraction(path: Path):
    """CPU-bound phase executed in a thread. Returns structured drafts."""
    doc = pdf_validator.open_pdf(path)
    try:
        pages = page_processor.process_pages(doc)
        sections = section_detector.detect_sections(pages)
        clauses = clause_segmenter.segment_clauses(pages)
        tables = table_extractor.extract_tables(doc)
        fields = information_extractor.extract_fields(clauses)
        return pages, sections, clauses, tables, fields
    finally:
        doc.close()


async def _clear_prior_extraction(db, analysis_id: str) -> None:
    for model in (ExtractedField, ExtractedTable, ExtractedClause, ExtractedSection, ExtractedPage):
        await db.execute(delete(model).where(model.analysis_id == analysis_id))
    await db.flush()


def _overview_from_fields(fields) -> dict:
    by_name = {}
    for f in fields:
        if f.field_name not in by_name and f.value:
            by_name[f.field_name] = f.value
    period = None
    if by_name.get("policy_start_date") and by_name.get("policy_end_date"):
        period = f"{by_name['policy_start_date']} to {by_name['policy_end_date']}"
    elif by_name.get("policy_start_date"):
        period = by_name["policy_start_date"]
    waiting_parts = [
        by_name.get("initial_waiting_period"),
        by_name.get("pre_existing_waiting_period"),
    ]
    return {
        "insurer": by_name.get("insurer"),
        "policy_name": by_name.get("policy_name"),
        "policy_type": by_name.get("policy_type"),
        "premium": by_name.get("premium_amount"),
        "sum_insured": by_name.get("sum_insured"),
        "policy_period": period,
        "waiting_periods": " | ".join(p for p in waiting_parts if p) or None,
        "copayment": by_name.get("copayment_percentage"),
        "important_conditions": None,  # derived in later analysis steps, not guessed here
    }


async def run_pipeline(
    db: AsyncSession, *, document: Document, analysis: Analysis, job_id: str | None
) -> PipelineOutcome:
    settings = get_settings()
    analysis.extraction_status = "processing"
    await db.flush()

    try:
        await _log(db, document=document, analysis=analysis, job_id=job_id,
                   stage="validating", message="Validating PDF structure.")
        path = storage_service.resolve_stored_path(document.storage_key)

        await _log(db, document=document, analysis=analysis, job_id=job_id,
                   stage="extracting_text", message="Extracting text page by page.")
        pages, sections, clauses, tables, fields = await asyncio.wait_for(
            asyncio.to_thread(_run_sync_extraction, path),
            timeout=settings.processing_timeout_seconds,
        )
        pages_needing_ocr = [p for p in pages if p.extraction_status in ("needs_ocr", "ocr_failed")]
        if any(p.extraction_method == "ocr_tesseract" for p in pages):
            await _log(db, document=document, analysis=analysis, job_id=job_id,
                       stage="performing_ocr", message="OCR applied to scanned page(s).")
        if pages_needing_ocr:
            await _log(db, document=document, analysis=analysis, job_id=job_id,
                       stage="performing_ocr", status="warning",
                       message=f"{len(pages_needing_ocr)} page(s) require OCR review.")
        await _log(db, document=document, analysis=analysis, job_id=job_id,
                   stage="cleaning_text", message="Normalizing text (originals preserved).")
        await _log(db, document=document, analysis=analysis, job_id=job_id,
                   stage="detecting_sections", message=f"Detected {len(sections)} section(s).")
        await _log(db, document=document, analysis=analysis, job_id=job_id,
                   stage="segmenting_clauses", message=f"Segmented {len(clauses)} clause(s).")
        await _log(db, document=document, analysis=analysis, job_id=job_id,
                   stage="extracting_fields", message=f"Extracted {len(fields)} field record(s).")
        # Publish stage logs/status now so polling clients can observe
        # granular progress while saving continues (expire_on_commit=False
        # keeps loaded objects usable across this commit).
        await db.commit()
        await _log(db, document=document, analysis=analysis, job_id=job_id,
                   stage="saving_results", message="Saving extraction results.")

        await _clear_prior_extraction(db, analysis.id)

        page_rows: dict[int, ExtractedPage] = {}
        for draft in pages:
            row = ExtractedPage(
                document_id=document.id,
                analysis_id=analysis.id,
                page_number=draft.page_number,
                extraction_method=draft.extraction_method,
                extraction_status=draft.extraction_status,
                original_text=draft.original_text,
                normalized_text=draft.normalized_text,
                char_count=draft.char_count,
                ocr_engine=draft.ocr_engine,
                ocr_language=draft.ocr_language,
                ocr_confidence=draft.ocr_confidence,
                error_message=draft.error_message,
            )
            db.add(row)
            page_rows[draft.page_number] = row
        await db.flush()

        section_rows: list[ExtractedSection] = []
        for draft in sections:
            row = ExtractedSection(
                document_id=document.id,
                analysis_id=analysis.id,
                title=draft.title,
                category=draft.category,
                start_page=draft.start_page,
                end_page=draft.end_page,
                detection_method=draft.detection_method,
            )
            db.add(row)
            section_rows.append(row)
        await db.flush()

        def section_for(clause_draft) -> ExtractedSection | None:
            match = None
            for row in section_rows:
                if row.title == clause_draft.section_title and row.start_page <= clause_draft.page_number:
                    match = row  # last matching section at or before this page
            return match

        clause_rows: list[ExtractedClause] = []
        for draft in clauses:
            section = section_for(draft)
            page_row = page_rows.get(draft.page_number)
            row = ExtractedClause(
                document_id=document.id,
                analysis_id=analysis.id,
                page_id=page_row.id if page_row else None,
                section_id=section.id if section else None,
                clause_number=draft.clause_number,
                parent_clause_number=draft.parent_clause_number,
                category=draft.category,
                original_text=draft.original_text,
                normalized_text=draft.normalized_text,
                page_number=draft.page_number,
                char_start=draft.char_start,
                char_end=draft.char_end,
                segmentation_method=draft.segmentation_method,
            )
            db.add(row)
            clause_rows.append(row)
        await db.flush()

        for draft in tables:
            page_row = page_rows.get(draft.page_number)
            db.add(ExtractedTable(
                document_id=document.id,
                analysis_id=analysis.id,
                page_id=page_row.id if page_row else None,
                page_number=draft.page_number,
                title=draft.title,
                headers=draft.headers,
                rows=draft.rows,
                original_text=draft.original_text,
                extraction_method="pymupdf_find_tables",
                validation_status=draft.validation_status,
            ))

        for draft in fields:
            clause_row = None
            if draft.clause_index is not None and draft.clause_index < len(clause_rows):
                clause_row = clause_rows[draft.clause_index]
            db.add(ExtractedField(
                document_id=document.id,
                analysis_id=analysis.id,
                clause_id=clause_row.id if clause_row else None,
                field_name=draft.field_name,
                value=draft.value,
                data_type=draft.data_type,
                original_text=draft.original_text,
                page_number=draft.page_number,
                extraction_method=draft.extraction_method,
                confidence=draft.confidence if hasattr(draft, "confidence") else None,
                validation_status=draft.validation_status,
            ))
        await db.flush()

        review_required = bool(pages_needing_ocr)
        analysis.overview = _overview_from_fields(fields)
        analysis.extraction_status = "review_required" if review_required else "completed"
        await _log(
            db, document=document, analysis=analysis, job_id=job_id,
            stage="review_required" if review_required else "completed",
            status="warning" if review_required else "info",
            message="Extraction complete; some pages require OCR review."
            if review_required else "Extraction complete.",
        )
        await db.flush()
        logger.info("pipeline.done document=%s pages=%s clauses=%s review=%s",
                    document.id, len(pages), len(clauses), review_required)
        return PipelineOutcome(success=True, review_required=review_required)

    except PipelineError as exc:
        analysis.extraction_status = "failed"
        analysis.error_code = exc.code
        analysis.error_message = exc.message
        await _log(db, document=document, analysis=analysis, job_id=job_id,
                   stage="failed", status="error", message=exc.message)
        await db.flush()
        return PipelineOutcome(success=False, error_code=exc.code, error_message=exc.message)
    except asyncio.TimeoutError:
        analysis.extraction_status = "failed"
        analysis.error_code = "processing_timeout"
        analysis.error_message = "Document processing timed out."
        await _log(db, document=document, analysis=analysis, job_id=job_id,
                   stage="failed", status="error", message="Processing timed out.")
        await db.flush()
        return PipelineOutcome(success=False, error_code="processing_timeout",
                               error_message="Document processing timed out.")
    except Exception:  # noqa: BLE001 - logged server-side; safe code to client
        logger.exception("pipeline.unexpected_failure document=%s", document.id)
        analysis.extraction_status = "failed"
        analysis.error_code = "extraction_failed"
        analysis.error_message = "The document could not be processed."
        try:
            await _log(db, document=document, analysis=analysis, job_id=job_id,
                       stage="failed", status="error", message="Extraction failed.")
            await db.flush()
        except Exception:  # noqa: BLE001 - caller will roll back and mark failed
            logger.exception("pipeline.failure_logging_failed document=%s", document.id)
        return PipelineOutcome(success=False, error_code="extraction_failed",
                               error_message="The document could not be processed.")



async def latest_stage(db: AsyncSession, analysis_id: str | None) -> str | None:
    if not analysis_id:
        return None
    row = await db.scalar(
        select(ProcessingLog)
        .where(ProcessingLog.analysis_id == analysis_id)
        .order_by(ProcessingLog.created_at.desc())
    )
    return row.stage if row else None
