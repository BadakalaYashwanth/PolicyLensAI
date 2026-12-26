"""Analysis-graph nodes (Step 9 §4 A–K).

Every node calls an EXISTING service (Step 4 pipeline, Step 5 ML,
Step 6 hybrid engine, Step 7 presentation builder) — the graph only
adds routing, retries, events and run persistence. All stages are
idempotent (delete-then-rewrite per analysis), so node retries and
checkpoint resumes cannot duplicate results.
"""

import asyncio
import functools
import json
import logging
import time

from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app.core.exceptions import ApiError
from app.database.base import utcnow
from app.database.models.agent_run import AgentRun
from app.database.models.analysis import Analysis
from app.database.models.analysis_conflict import AnalysisConflict
from app.database.models.analysis_job import AnalysisJob
from app.database.models.clause_prediction import ClausePrediction
from app.database.models.document import Document
from app.database.models.finding import AnalysisFinding
from app.database.models.insurance_finding import InsuranceFinding
from app.database.models.rule_execution import RuleExecution
from app.database.session import async_session
from app.services import analysis_service
from app.services.agent import events as agent_events
from app.services.agent.state import STAGE_LABELS, AgentState

logger = logging.getLogger("policylens.agent.nodes")

_TRANSIENT = (OperationalError, TimeoutError, ConnectionError, OSError)


def graph_node(name: str, *, max_retries: int = 2):
    """Wrap a node function with timing, events and transient retries.

    - Domain failures: node returns {"failed_node": name, ...} → event
      `failed`, no retry (permanent).
    - ApiError: permanent, safe message recorded, no retry.
    - Transient exceptions (DB locks, timeouts): retried up to
      `max_retries` with small backoff, then failed.
    - Any other exception: failed with generic safe code (no retry).
    The wrapper never raises into the graph; routing sends failures
    to `error_handler` via state.
    """

    def deco(fn):
        @functools.wraps(fn)
        async def wrapper(state: AgentState) -> dict:
            run_id = state.get("run_id")
            label = STAGE_LABELS.get(name, name)
            started = time.monotonic()
            attempt = 0
            while True:
                try:
                    update = await fn(state) or {}
                    duration_ms = int((time.monotonic() - started) * 1000)
                    failed = update.get("failed_node") == name
                    await agent_events.record_event(
                        run_id, name, "failed" if failed else "completed",
                        duration_ms, attempt,
                        detail=(update.get("errors") or [{}])[0].get("code") if failed else None,
                    )
                    update["node_events"] = [{
                        "node": name, "label": label,
                        "status": "failed" if failed else "completed",
                        "duration_ms": duration_ms, "retries": attempt,
                    }]
                    update["current_stage"] = label
                    return update
                except ApiError as exc:
                    duration_ms = int((time.monotonic() - started) * 1000)
                    await agent_events.record_event(run_id, name, "failed", duration_ms, attempt, detail=exc.code)
                    return {
                        "failed_node": name,
                        "errors": [{"code": exc.code, "message": exc.message, "node": name, "retryable": False}],
                        "node_events": [{"node": name, "label": label, "status": "failed", "duration_ms": duration_ms, "retries": attempt}],
                        "current_stage": label,
                    }
                except Exception as exc:  # noqa: BLE001 - mapped to safe state failure
                    if isinstance(exc, _TRANSIENT) and attempt < max_retries:
                        attempt += 1
                        logger.warning("agent.node_retry run=%s node=%s attempt=%d error=%s", run_id, name, attempt, type(exc).__name__)
                        await asyncio.sleep(0.2 * attempt)
                        continue
                    duration_ms = int((time.monotonic() - started) * 1000)
                    logger.exception("agent.node_failed run=%s node=%s", run_id, name)
                    await agent_events.record_event(run_id, name, "failed", duration_ms, attempt, detail="node_failed")
                    return {
                        "failed_node": name,
                        "errors": [{"code": "node_failed", "message": agent_events.safe_message("node_failed"), "node": name, "retryable": isinstance(exc, _TRANSIENT)}],
                        "node_events": [{"node": name, "label": label, "status": "failed", "duration_ms": duration_ms, "retries": attempt}],
                        "current_stage": label,
                    }

        return wrapper

    return deco


def _failure(node: str, code: str) -> dict:
    return {
        "failed_node": node,
        "errors": [{"code": code, "message": agent_events.safe_message(code), "node": node, "retryable": False}],
    }


# ----------------------------------------------------------------------
# A. Request validation
# ----------------------------------------------------------------------
@graph_node("validate_access")
async def validate_access(state: AgentState) -> dict:
    user_id = state.get("user_id")
    document_id = state.get("document_id")
    if not user_id or not document_id:
        raise ApiError(422, "validation_error", agent_events.safe_message("validation_error"))
    async with async_session() as db:
        document = await db.get(Document, document_id)
        if document is None or document.owner_id != user_id:
            raise ApiError(404, "not_found", agent_events.safe_message("not_found"))
        update: dict = {"document_status": document.processing_status}
        if state.get("analysis_id"):
            analysis = await db.get(Analysis, state["analysis_id"])
            if (
                analysis is None
                or analysis.owner_id != user_id
                or analysis.document_id != document_id
            ):
                raise ApiError(404, "not_found", agent_events.safe_message("not_found"))
            update["analysis_id"] = analysis.id
    return update


# ----------------------------------------------------------------------
# B. Document status
# ----------------------------------------------------------------------
@graph_node("check_status")
async def check_status(state: AgentState) -> dict:
    async with async_session() as db:
        document = await db.get(Document, state["document_id"])
        analysis = await analysis_service.get_latest_analysis(
            db, document_id=document.id, owner_id=state["user_id"]
        )
        created = False
        if analysis is None:
            analysis, job = await analysis_service.initiate_analysis(db, document=document)
            await db.commit()
            created = True
            job_id = job.id
            analysis_id = analysis.id
        else:
            analysis_id = analysis.id
            job = await db.scalar(
                select(AnalysisJob)
                .where(AnalysisJob.analysis_id == analysis.id)
                .order_by(AnalysisJob.created_at.desc())
                .limit(1)
            )
            job_id = job.id if job else None

        presentation_count = await db.scalar(
            select(func.count()).select_from(AnalysisFinding).where(
                AnalysisFinding.analysis_id == analysis_id
            )
        )
        # Keep the run record pointing at the analysis being processed.
        if state.get("run_id"):
            run = await db.get(AgentRun, state["run_id"])
            if run is not None and run.analysis_id != analysis_id:
                run.analysis_id = analysis_id
                await db.commit()

        extraction_done = analysis.extraction_status in ("completed", "review_required")
        all_done = (
            extraction_done
            and analysis.ml_status == "completed"
            and analysis.hybrid_status == "completed"
        )
        return {
            "analysis_id": analysis_id,
            "job_id": job_id,
            "extraction_status": analysis.extraction_status,
            "ml_status": analysis.ml_status,
            "hybrid_status": analysis.hybrid_status,
            "document_status": document.processing_status,
            "reused_existing": bool(all_done and not created),
            "presentation_exists": bool(presentation_count),
        }


# ----------------------------------------------------------------------
# Extraction (Step 4 pipeline; runs only when extraction is incomplete)
# ----------------------------------------------------------------------
@graph_node("extract_document")
async def extract_document(state: AgentState) -> dict:
    from app.services.document_processing.pipeline import run_pipeline

    async with async_session() as db:
        document = await db.get(Document, state["document_id"])
        analysis = await db.get(Analysis, state["analysis_id"])
        analysis.analysis_status = "processing"
        analysis.started_at = utcnow()
        if document is not None:
            document.processing_status = "processing"
        await db.commit()

        outcome = await run_pipeline(
            db, document=document, analysis=analysis, job_id=state.get("job_id")
        )
        await db.commit()
        if not outcome.success:
            analysis.analysis_status = "failed"
            analysis.completed_at = utcnow()
            if document is not None:
                document.processing_status = "failed"
            await db.commit()
            code = outcome.error_code or "extraction_failed"
            return {
                **_failure("extract_document", code),
                "extraction_status": analysis.extraction_status,
            }
        if document is not None:
            document.processing_status = (
                "review_required" if outcome.review_required else "completed"
            )
        await db.commit()
        return {
            "extraction_status": analysis.extraction_status,
            "document_status": document.processing_status if document else None,
        }


# ----------------------------------------------------------------------
# C. ML analysis (Step 5 service)
# ----------------------------------------------------------------------
@graph_node("ml_analysis")
async def ml_analysis(state: AgentState) -> dict:
    from app.services.ml_service import run_ml_analysis

    async with async_session() as db:
        document = await db.get(Document, state["document_id"])
        analysis = await db.get(Analysis, state["analysis_id"])
        status = await run_ml_analysis(db, document=document, analysis=analysis)
        await db.commit()
        count = await db.scalar(
            select(func.count()).select_from(ClausePrediction).where(
                ClausePrediction.analysis_id == analysis.id
            )
        )
        model_version = await db.scalar(
            select(ClausePrediction.model_version)
            .where(ClausePrediction.analysis_id == analysis.id)
            .limit(1)
        )
        update: dict = {
            "ml_status": status,
            "ml_attempted": True,
            "ml_summary": {"model_version": model_version, "predictions": int(count or 0)},
        }
        if status != "completed":
            # Existing Step 5 semantics: ML failure must not destroy a
            # completed extraction; hybrid proceeds without predictions.
            update["warnings"] = [{
                "code": f"ml_{status}",
                "message": agent_events.safe_message("ml_failed"),
                "node": "ml_analysis",
            }]
        return update


# ----------------------------------------------------------------------
# D/E/F/G. Hybrid engine (rules + RAG + validation + LLM/template + conflicts)
# ----------------------------------------------------------------------
@graph_node("hybrid_analysis")
async def hybrid_analysis(state: AgentState) -> dict:
    from app.services.insurance_analysis.engine import run_hybrid_analysis

    async with async_session() as db:
        document = await db.get(Document, state["document_id"])
        analysis = await db.get(Analysis, state["analysis_id"])
        await run_hybrid_analysis(db, document=document, analysis=analysis)
        await db.commit()
        findings = await db.scalar(
            select(func.count()).select_from(InsuranceFinding).where(
                InsuranceFinding.analysis_id == analysis.id
            )
        )
        executions = await db.scalar(
            select(func.count()).select_from(RuleExecution).where(
                RuleExecution.analysis_id == analysis.id
            )
        )
        conflicts = await db.scalar(
            select(func.count()).select_from(AnalysisConflict).where(
                AnalysisConflict.analysis_id == analysis.id
            )
        )
        return {
            "hybrid_status": analysis.hybrid_status,
            "hybrid_attempted": True,
            "rule_engine_results": {
                "findings": int(findings or 0),
                "executions": int(executions or 0),
                "conflicts": int(conflicts or 0),
            },
        }


# ----------------------------------------------------------------------
# H/I. Pros/Cons + Questions (Step 7 presentation builder)
# ----------------------------------------------------------------------
@graph_node("presentation")
async def presentation(state: AgentState) -> dict:
    from app.services.presentation import build_presentation

    async with async_session() as db:
        document = await db.get(Document, state["document_id"])
        analysis = await db.get(Analysis, state["analysis_id"])
        total = await db.scalar(
            select(func.count()).select_from(AnalysisFinding).where(
                AnalysisFinding.analysis_id == analysis.id
            )
        )
        if not total and analysis.hybrid_status == "completed" and document is not None:
            await build_presentation(db, document=document, analysis=analysis)
            await db.commit()
        counts = await _presentation_counts(db, analysis.id)
        return {**counts, "presentation_stage_done": True}


async def _presentation_counts(db, analysis_id: str) -> dict:
    counts = {"pros_count": 0, "cons_count": 0, "questions_count": 0}
    rows = (
        await db.execute(
            select(AnalysisFinding.kind, func.count())
            .where(AnalysisFinding.analysis_id == analysis_id)
            .group_by(AnalysisFinding.kind)
        )
    ).all()
    for kind, n in rows:
        if kind == "pro":
            counts["pros_count"] = int(n)
        elif kind == "con":
            counts["cons_count"] = int(n)
        elif kind == "question":
            counts["questions_count"] = int(n)
    return counts


# ----------------------------------------------------------------------
# F (gate). Evidence verification over stored presentation rows
# ----------------------------------------------------------------------
@graph_node("verify_results")
async def verify_results(state: AgentState) -> dict:
    async with async_session() as db:
        rows = list(
            (
                await db.scalars(
                    select(AnalysisFinding).where(
                        AnalysisFinding.analysis_id == state["analysis_id"]
                    )
                )
            ).all()
        )
        unsupported_presented = 0
        for row in rows:
            extra = row.extra or {}
            if isinstance(extra, str):
                try:
                    extra = json.loads(extra)
                except ValueError:
                    extra = {}
            if isinstance(extra, dict) and extra.get("validation_status") == "unsupported":
                unsupported_presented += 1
        conflicts_open = await db.scalar(
            select(func.count()).select_from(AnalysisConflict).where(
                AnalysisConflict.analysis_id == state["analysis_id"],
                AnalysisConflict.resolution_status == "open",
            )
        )
        summary = {
            "presented": len(rows),
            "unsupported_presented": unsupported_presented,
            "conflicts_open": int(conflicts_open or 0),
        }
        if unsupported_presented:
            # Evidence gate (§12): the LLM/presentation layer must never
            # present unsupported findings as facts. Block completion.
            return {**_failure("verify_results", "unsupported_presented"), "evidence_validation": summary}
        counts = await _presentation_counts(db, state["analysis_id"])
        return {"evidence_validation": summary, **counts}


# ----------------------------------------------------------------------
# Scenario 6: previously completed analysis — load, don't reprocess
# ----------------------------------------------------------------------
@graph_node("load_existing")
async def load_existing(state: AgentState) -> dict:
    async with async_session() as db:
        analysis = await db.get(Analysis, state["analysis_id"])
        counts = await _presentation_counts(db, analysis.id)
        findings = await db.scalar(
            select(func.count()).select_from(InsuranceFinding).where(
                InsuranceFinding.analysis_id == analysis.id
            )
        )
        conflicts = await db.scalar(
            select(func.count()).select_from(AnalysisConflict).where(
                AnalysisConflict.analysis_id == analysis.id
            )
        )
        predictions = await db.scalar(
            select(func.count()).select_from(ClausePrediction).where(
                ClausePrediction.analysis_id == analysis.id
            )
        )
        model_version = await db.scalar(
            select(ClausePrediction.model_version)
            .where(ClausePrediction.analysis_id == analysis.id)
            .limit(1)
        )
        return {
            **counts,
            "presentation_stage_done": True,
            "reused_existing": True,
            "ml_summary": {"model_version": model_version, "predictions": int(predictions or 0)},
            "rule_engine_results": {
                "findings": int(findings or 0),
                "executions": 0,
                "conflicts": int(conflicts or 0),
            },
        }


# ----------------------------------------------------------------------
# J. Persistence
# ----------------------------------------------------------------------
@graph_node("persist_run")
async def persist_run(state: AgentState) -> dict:
    async with async_session() as db:
        run_id = state.get("run_id")
        if run_id:
            run = await db.get(AgentRun, run_id)
            if run is not None:
                run.status = "completed"
                run.finished_at = utcnow()
                run.reused_existing = bool(state.get("reused_existing"))
                if state.get("analysis_id"):
                    run.analysis_id = state["analysis_id"]
        if state.get("analysis_id"):
            analysis = await db.get(Analysis, state["analysis_id"])
            if analysis is not None and state.get("hybrid_status") == "completed":
                analysis.analysis_status = "completed"
                analysis.completed_at = utcnow()
            document = await db.get(Document, state["document_id"]) if state.get("document_id") else None
            if document is not None and analysis is not None:
                if analysis.extraction_status in ("completed", "review_required"):
                    document.processing_status = (
                        "review_required"
                        if analysis.extraction_status == "review_required"
                        else "completed"
                    )
        await db.commit()
    return {"final_status": "completed"}


# ----------------------------------------------------------------------
# Error handling + final response (shared shape)
# ----------------------------------------------------------------------
@graph_node("error_handler", max_retries=0)
async def error_handler(state: AgentState) -> dict:
    errors = state.get("errors") or []
    message = errors[0].get("message") if errors else agent_events.safe_message("node_failed")
    await agent_events.set_run_status(
        state.get("run_id"), "failed",
        current_stage="Finishing up", error_message=message, finished=True,
    )
    return {"final_status": "failed", "current_stage": "Finishing up"}


@graph_node("final_response", max_retries=0)
async def final_response(state: AgentState) -> dict:
    final = state.get("final_status") or "completed"
    if final == "completed":
        # Analysis graph finalizes in persist_run; assistant graph relies
        # on this node. Idempotent either way.
        await agent_events.set_run_status(state.get("run_id"), "completed", finished=True)
    return {"final_status": final}


# ----------------------------------------------------------------------
# Conditional routing
# ----------------------------------------------------------------------
def route_next(state: AgentState) -> str:
    """First incomplete stage wins — completed work is never redone."""
    if state.get("failed_node"):
        return "error_handler"
    if state.get("extraction_status") not in ("completed", "review_required"):
        return "extract_document"
    if state.get("ml_status") != "completed" and not state.get("ml_attempted"):
        return "ml_analysis"
    if state.get("hybrid_status") != "completed" and not state.get("hybrid_attempted"):
        return "hybrid_analysis"
    if state.get("presentation_stage_done"):
        return "verify_results"
    if state.get("reused_existing") and state.get("presentation_exists"):
        return "load_existing"
    return "presentation"


def route_after_verify(state: AgentState) -> str:
    return "error_handler" if state.get("failed_node") else "persist_run"


def route_after_persist(state: AgentState) -> str:
    return "error_handler" if state.get("failed_node") else "final_response"
