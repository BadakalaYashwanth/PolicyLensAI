"""Hybrid analysis engine orchestration (Step 6 §3).

Extracted clauses/entities (Step 4+5)
  -> deterministic rule engine
  -> document-scoped RAG retrieval (exceptions / cross-references)
  -> conflict detection
  -> evidence validation
  -> explanation (template by default; guarded LLM only if configured)
  -> stored InsuranceFinding / RuleExecution / AnalysisConflict rows

Unsupported findings (validation_status=unsupported) are stored with an
explicit "insufficient evidence" explanation — never presented as facts.
"""

import json
import logging

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.analysis import Analysis
from app.database.models.analysis_conflict import AnalysisConflict
from app.database.models.document import Document
from app.database.models.insurance_finding import InsuranceFinding
from app.database.models.rule_execution import RuleExecution
from app.services.insurance_analysis.context import AnalysisContext, load_context
from app.services.insurance_analysis.conflict_detector import detect_conflicts
from app.services.insurance_analysis.evidence_validator import validate_result
from app.services.insurance_analysis.llm_explainer import PROMPT_VERSION, get_explainer
from app.services.insurance_analysis.rag_retriever import DocumentRagRetriever
from app.services.insurance_analysis.rule_executor import execute_rules

logger = logging.getLogger("policylens.hybrid")


async def run_hybrid_analysis(db: AsyncSession, *, document: Document, analysis: Analysis) -> str:
    """Run the full hybrid engine for one analysis attempt. Idempotent per
    attempt (previous Step 6 rows for the attempt are replaced)."""
    analysis.hybrid_status = "processing"
    await db.flush()

    try:
        ctx = await load_context(db, document=document, analysis=analysis)
        results, executions = execute_rules(ctx)
        conflict_drafts, conflict_clause_ids = detect_conflicts(ctx)
        retriever = DocumentRagRetriever(ctx)
        explainer = get_explainer()

        # Replace previous Step 6 outputs for this attempt (idempotent re-run).
        await db.execute(delete(InsuranceFinding).where(InsuranceFinding.analysis_id == analysis.id))
        await db.execute(delete(RuleExecution).where(RuleExecution.analysis_id == analysis.id))
        await db.execute(delete(AnalysisConflict).where(AnalysisConflict.analysis_id == analysis.id))

        for ex in executions:
            db.add(
                RuleExecution(
                    document_id=document.id,
                    analysis_id=analysis.id,
                    rule_id=ex["rule_id"],
                    category=ex["category"],
                    status=ex["status"],
                    extracted_value=ex["extracted_value"],
                    clause_id=ex["clause_id"],
                    page_number=ex["page_number"],
                    evidence_status=ex["evidence_status"],
                    detail_json=json.dumps(ex["detail"]),
                )
            )

        for draft in conflict_drafts:
            db.add(
                AnalysisConflict(
                    document_id=document.id,
                    analysis_id=analysis.id,
                    conflict_type=draft.conflict_type,
                    severity=draft.severity,
                    description=draft.description,
                    related_evidence_json=json.dumps(draft.related_evidence),
                    resolution_status="open",
                    requires_review=True,
                )
            )

        for result in results:
            outcome = validate_result(ctx, result, retriever, conflict_clause_ids)
            exception_excerpts = [h.get("excerpt", "") for h in outcome.exception_hits if h.get("excerpt")]

            if outcome.status == "unsupported":
                summary = (
                    f"Insufficient evidence: the finding '{result.title}' could not be verified "
                    "against the stored policy text and is not presented as a policy fact."
                )
                detailed = summary + f" Validation reasons: {'; '.join(outcome.reasons)}."
                method = "none_insufficient_evidence"
            else:
                explanation = await explainer.explain(result, outcome.status, exception_excerpts)
                summary = explanation.summary
                detailed = explanation.detailed_explanation
                method = explainer.name

            primary = result.evidence[0] if result.evidence else None
            primary_cc = ctx.clause_by_id(primary.clause_id) if primary else None
            evidence_list = [
                {"clause_id": ev.clause_id, "page_number": ev.page_number, "excerpt": ev.excerpt}
                for ev in result.evidence
            ]
            for hit in outcome.exception_hits:
                evidence_list.append({
                    "clause_id": hit.get("clause_id"),
                    "page_number": hit.get("page_number"),
                    "excerpt": hit.get("excerpt"),
                    "relation": "exception_or_related",
                    "retrieval_score": hit.get("score"),
                })

            top_prob = None
            if primary_cc is not None and primary_cc.prediction is not None:
                top_prob = primary_cc.prediction.top_probability

            db.add(
                InsuranceFinding(
                    document_id=document.id,
                    analysis_id=analysis.id,
                    category=result.category,
                    title=result.title,
                    summary=summary,
                    detailed_explanation=detailed,
                    explanation_method=method,
                    extracted_value=result.extracted_value,
                    original_clause_text=primary_cc.clause.original_text if primary_cc else None,
                    supporting_excerpt=primary.excerpt if primary else None,
                    evidence_json=json.dumps(evidence_list),
                    page_number=result.page_number,
                    clause_id=result.clause_id,
                    rule_id=result.rule_id,
                    ml_prediction_json=json.dumps(ctx.ml_snapshot(primary_cc) if primary_cc else {}),
                    model_version=ctx.model_version,
                    evidence_status=result.evidence_status,
                    validation_status=outcome.status,
                    confidence_metadata_json=json.dumps({
                        "top_probability": top_prob,
                        "prompt_version": PROMPT_VERSION,
                        "explainer": method,
                        "validation_reasons": outcome.reasons,
                        "retrieval_diagnostics": retriever.diagnostics(),
                        "rule_detail": result.detail or {},
                    }),
                    requires_review=bool(result.requires_review or outcome.requires_review),
                )
            )

        # Step 7: presentation layer (Pros/Cons/Questions) from these findings.
        # Savepoint: a presentation failure rolls back only presentation rows.
        try:
            from app.services.presentation import build_presentation

            async with db.begin_nested():
                await build_presentation(db, document=document, analysis=analysis)
        except Exception:  # noqa: BLE001 - presentation failure must not lose findings
            logger.exception("presentation.failed analysis=%s", analysis.id)

        analysis.hybrid_status = "completed"
        await db.flush()
        logger.info(
            "hybrid.completed analysis=%s findings=%d executions=%d conflicts=%d explainer=%s",
            analysis.id, len(results), len(executions), len(conflict_drafts), explainer.name,
        )
        return "completed"
    except Exception:  # noqa: BLE001 - hybrid failure never touches extraction/ML data
        logger.exception("hybrid.failed analysis=%s", analysis.id)
        analysis.hybrid_status = "failed"
        await db.flush()
        return "failed"


async def run_hybrid_analysis_task(analysis_id: str, document_id: str) -> None:
    """Background-task entry point for POST /documents/{id}/run-analysis."""
    from app.database.session import async_session
    from app.services.ml_service import run_ml_analysis

    async with async_session() as db:
        document = await db.get(Document, document_id)
        analysis = await db.get(Analysis, analysis_id)
        if document is None or analysis is None:
            return
        if analysis.ml_status != "completed":
            try:
                await run_ml_analysis(db, document=document, analysis=analysis)
                await db.commit()
                analysis = await db.get(Analysis, analysis_id)
            except Exception:  # noqa: BLE001 - proceed with whatever ML state exists
                await db.rollback()
                analysis = await db.get(Analysis, analysis_id)
        await run_hybrid_analysis(db, document=document, analysis=analysis)
        await db.commit()
