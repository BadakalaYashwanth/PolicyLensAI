"""Report lifecycle service (Step 10).

Reuses the Step 3 ownership helpers. Generation is rendered from SAVED
analysis data only (`reporting.data`) by `reporting.pdf` — never a fresh
analysis, never an LLM call. Reports are versioned per
(analysis, report_type) and never overwrite previous versions.
"""

import asyncio
import logging
import time
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ApiError, conflict, not_found
from app.database.models.analysis import Analysis
from app.database.models.document import Document
from app.database.models.report import Report
from app.database.session import async_session as SessionLocal
from app.services import storage_service
from app.services.analysis_service import get_owned_analysis
from app.services.reporting.data import prepare_report_data
from app.services.reporting.pdf import render_report

logger = logging.getLogger("app.reports")

REPORT_GENERATING_MESSAGE = "Report generation is not available yet."


def generation_not_ready() -> ApiError:
    """Kept for API compatibility with the Step 3 stub surface."""
    return conflict("generation_not_ready", REPORT_GENERATING_MESSAGE)


async def ensure_document_owned(
    db: AsyncSession, *, document_id: str, owner_id: str
) -> Document:
    document = await db.get(Document, document_id)
    if document is None or document.owner_id != owner_id:
        raise not_found("Document")
    return document


async def get_owned_report(
    db: AsyncSession, *, report_id: str, owner_id: str
) -> Report:
    report = await db.get(Report, report_id)
    if report is None or report.owner_id != owner_id:
        raise not_found("Report")
    return report


async def get_latest_report(
    db: AsyncSession, *, document_id: str, owner_id: str
) -> Report | None:
    return await db.scalar(
        select(Report)
        .where(Report.document_id == document_id, Report.owner_id == owner_id)
        .order_by(Report.created_at.desc())
        .limit(1)
    )


async def list_reports(
    db: AsyncSession, *, owner_id: str, document_id: str | None = None
) -> list[Report]:
    stmt = (
        select(Report)
        .where(Report.owner_id == owner_id)
        .order_by(Report.created_at.desc())
    )
    if document_id:
        stmt = stmt.where(Report.document_id == document_id)
    return list((await db.scalars(stmt)).all())


def _generation_blocked_reason(analysis: Analysis) -> str | None:
    """Reports require a completed extraction (facts come from the saved
    extraction/presentation rows). ML/hybrid enrichment is optional —
    its absence renders from extraction data only, clearly."""
    if analysis.extraction_status == "completed" and analysis.analysis_status in (
        "completed",
        "processing",
        "queued",
    ):
        return None
    if analysis.analysis_status == "failed" or analysis.extraction_status == "failed":
        return "The analysis failed. Re-run the analysis first."
    if analysis.extraction_status in ("processing", "not_started") or analysis.analysis_status in (
        "queued",
        "processing",
    ):
        return "Analysis is still in progress. Wait for it to finish before generating a report."
    return "Analysis has not completed yet; generate the report once it finishes."


async def create_report(
    db: AsyncSession,
    *,
    owner_id: str,
    document_id: str,
    analysis_id: str | None,
    report_type: str,
    language: str,
) -> Report:
    document = await ensure_document_owned(db, document_id=document_id, owner_id=owner_id)
    if analysis_id:
        analysis = await get_owned_analysis(
            db, analysis_id=analysis_id, owner_id=owner_id
        )
        if analysis.document_id != document.id:
            raise not_found("Analysis")
    else:
        from app.services.analysis_service import get_latest_analysis

        analysis = await get_latest_analysis(db, document_id=document.id, owner_id=owner_id)
        if analysis is None:
            raise conflict("no_analysis", "Run an analysis before generating a report.")
    reason = _generation_blocked_reason(analysis)
    if reason:
        raise conflict("analysis_not_ready", reason)

    from app.services.translation_service import validate_language

    language = validate_language(language)
    version = await db.scalar(
        select(func.max(Report.version)).where(
            Report.analysis_id == analysis.id,
            Report.report_type == report_type,
        )
    )
    report = Report(
        document_id=document.id,
        analysis_id=analysis.id,
        owner_id=owner_id,
        status="pending",
        language=language,
        report_type=report_type,
        version=int(version or 0) + 1,
        storage_key=None,
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)
    return report


def schedule_generation(report_id: str) -> None:
    """Fire-and-forget background generation (same pattern as jobs)."""
    task = asyncio.get_running_loop().create_task(run_generation(report_id))
    task.add_done_callback(lambda t: t.exception() if not t.cancelled() else None)


async def run_generation(report_id: str) -> None:
    """Render the report from saved data; never raises to callers."""
    started = time.monotonic()
    storage_key = None
    async with SessionLocal() as db:
        report = await db.get(Report, report_id)
        if report is None:
            return
        report.status = "generating"
        report.error_message = None
        await db.commit()
        try:
            document = await db.get(Document, report.document_id)
            analysis = await db.get(Analysis, report.analysis_id)
            if document is None or analysis is None:
                raise RuntimeError("source record missing")
            data = await prepare_report_data(
                db,
                report=report,
                document=document,
                analysis=analysis,
                generated_at=datetime.now(timezone.utc),
            )
            pdf_bytes = await asyncio.to_thread(render_report, data)
            storage_key, _sha = storage_service.save_report_pdf(report_id, pdf_bytes)
            # Step 14: record how the localized text was produced.
            report.translation_status = getattr(data, "translation_status", "source")
            report.original_language = getattr(data, "original_language", "en")
            report.storage_key = storage_key
            report.file_size_bytes = len(pdf_bytes)
            report.error_message = None
            report.status = "ready"
            await db.commit()
            logger.info(
                "report_ready report=%s analysis=%s type=%s size=%d duration_ms=%d",
                report_id, report.analysis_id, report.report_type,
                len(pdf_bytes), int((time.monotonic() - started) * 1000),
            )
        except Exception:
            logger.exception("report_generation_failed report=%s", report_id)
            try:
                report.status = "failed"
                report.error_message = "Report generation failed. Please try again."
                report.storage_key = None
                await db.commit()
            except Exception:
                await db.rollback()
            if storage_key:
                storage_service.delete_stored_file(storage_key)


async def delete_report(db: AsyncSession, *, report: Report) -> None:
    if report.storage_key:
        storage_service.delete_stored_file(report.storage_key)
    await db.delete(report)
    await db.commit()


def stale_analysis_ids(latest_by_document: dict[str, str], reports: list[Report]) -> dict[str, str]:
    """Map report_id -> latest analysis id when the report is outdated."""
    out: dict[str, str] = {}
    for r in reports:
        latest = latest_by_document.get(r.document_id)
        if latest and r.analysis_id and r.analysis_id != latest:
            out[r.id] = latest
    return out
