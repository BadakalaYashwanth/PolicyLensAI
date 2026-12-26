"""Analysis job service — Step 4 integrates the PDF processing pipeline.

Architecture (unchanged boundary from Step 3): jobs are rows in
`analysis_jobs` executed by an in-process background task
(`process_analysis_job`). Step 4's processor now runs the real document
processing pipeline (validate → extract/OCR → clean → sections → clauses →
tables → fields). No ML/RAG/LLM work happens yet (Steps 5–9).

Production note: before long-running assurance workloads grow (ML/RAG stages),
move execution to a durable worker/queue (Celery + Redis or RQ). The swap
point remains this module: enqueue in the analyse endpoint, execute here.
State transitions still never expose internal exceptions to clients.
"""

import logging

from app.database.base import utcnow
from app.database.models.analysis import Analysis
from app.database.models.analysis_job import AnalysisJob
from app.database.models.document import Document
from app.database.session import async_session
from app.services.document_processing.pipeline import run_pipeline

logger = logging.getLogger("policylens.jobs")


def empty_overview() -> dict:
    """Structured-empty overview (Step 3 §9 keys, all unknown yet)."""
    return {
        "insurer": None,
        "policy_name": None,
        "policy_type": None,
        "premium": None,
        "sum_insured": None,
        "policy_period": None,
        "waiting_periods": None,
        "copayment": None,
        "important_conditions": None,
    }


async def process_analysis_job(analysis_id: str, job_id: str) -> None:
    """Execute one queued job (wrapper: failure marking in a fresh session)."""
    try:
        await _execute_job(analysis_id, job_id)
    except Exception:  # noqa: BLE001 - logged, mapped to safe failed state
        # Runs AFTER _execute_job's session has rolled back/closed, so the
        # failure-marking session never contends with a dangling transaction
        # (important on SQLite, good hygiene everywhere).
        logger.exception("job.failed analysis=%s job=%s", analysis_id, job_id)
        await _mark_failed(analysis_id, job_id)


async def _execute_job(analysis_id: str, job_id: str) -> None:
    async with async_session() as db:
        job = await db.get(AnalysisJob, job_id)
        analysis = await db.get(Analysis, analysis_id)
        if job is None or analysis is None:
            logger.error("job.missing analysis=%s job=%s", analysis_id, job_id)
            return
        document = await db.get(Document, analysis.document_id)
        now = utcnow()

        job.job_status = "processing"
        job.started_at = now
        analysis.analysis_status = "processing"
        analysis.started_at = now
        analysis.extraction_status = "processing"
        if document is not None:
            document.processing_status = "processing"
        await db.commit()
        logger.info("job.processing job=%s analysis=%s", job_id, analysis_id)

        outcome = await run_pipeline(db, document=document, analysis=analysis, job_id=job.id)
        if outcome.success and document is not None:
            # Step 5: ML predictions run after deterministic extraction.
            # Failures here only affect ml_status — extraction results and
            # the original clause text are never altered by ML.
            try:
                from app.services.ml_service import run_ml_analysis

                await run_ml_analysis(db, document=document, analysis=analysis)
            except Exception:  # noqa: BLE001 - ML must not fail a completed extraction
                logger.exception("ml.failed analysis=%s", analysis_id)
                analysis.ml_status = "failed"
            # Step 6: hybrid engine over extraction + ML results. Failure only
            # sets hybrid_status; extraction and ML rows are never altered.
            try:
                from app.services.insurance_analysis.engine import run_hybrid_analysis

                await run_hybrid_analysis(db, document=document, analysis=analysis)
            except Exception:  # noqa: BLE001
                logger.exception("hybrid.failed analysis=%s", analysis_id)
                analysis.hybrid_status = "failed"
        done_at = utcnow()
        if outcome.success:
            job.job_status = "completed"
            job.completed_at = done_at
            job.error_code = None
            job.error_message = None
            analysis.analysis_status = "completed"
            analysis.completed_at = done_at
            if document is not None:
                document.processing_status = (
                    "review_required" if outcome.review_required else "completed"
                )
        else:
            job.job_status = "failed"
            job.completed_at = done_at
            job.error_code = outcome.error_code
            job.error_message = outcome.error_message
            analysis.analysis_status = "failed"
            analysis.completed_at = done_at
            analysis.error_code = outcome.error_code
            analysis.error_message = outcome.error_message
            if document is not None:
                document.processing_status = "failed"
        await db.commit()
        logger.info(
            "job.%s job=%s analysis=%s",
            "completed" if outcome.success else "failed",
            job_id,
            analysis_id,
        )


async def _mark_failed(analysis_id: str, job_id: str) -> None:
    async with async_session() as db:
        job = await db.get(AnalysisJob, job_id)
        analysis = await db.get(Analysis, analysis_id)
        now = utcnow()
        if job is not None:
            job.job_status = "failed"
            job.error_code = "job_processing_failed"
            job.error_message = "The analysis job could not be completed."
            job.completed_at = now
        if analysis is not None:
            analysis.analysis_status = "failed"
            analysis.extraction_status = "failed"
            analysis.error_code = "job_processing_failed"
            analysis.error_message = "The analysis could not be completed."
            analysis.completed_at = now
            document = await db.get(Document, analysis.document_id)
            if document is not None:
                document.processing_status = "failed"
        await db.commit()
