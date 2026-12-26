"""ML analysis service (Step 5, Task E).

Runs the inference service over a document's extracted clauses and stores
ClausePrediction rows. Original clause text is never modified. If the
model artifact is unavailable, ml_status becomes "unavailable" and no
predictions are fabricated. Re-running replaces rows for that analysis
attempt (idempotent), keeping other attempts untouched.
"""

import json
import logging

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.analysis import Analysis
from app.database.models.clause_prediction import ClausePrediction
from app.database.models.document import Document
from app.database.models.extracted_clause import ExtractedClause
from ml.inference.service import (
    get_model_metadata,
    run_ml_analysis_for_texts,
)

logger = logging.getLogger("policylens.ml")


async def run_ml_analysis(db: AsyncSession, *, document: Document, analysis: Analysis) -> str:
    """Classify + extract + restrictions for all clauses of one analysis.

    Returns the resulting ml_status. Commits are left to the caller when
    invoked inside the extraction job; standalone invocation commits here.
    """
    clauses = list(
        (
            await db.scalars(
                select(ExtractedClause)
                .where(ExtractedClause.analysis_id == analysis.id)
                .order_by(ExtractedClause.page_number.asc(), ExtractedClause.id.asc())
            )
        ).all()
    )

    analysis.ml_status = "processing"
    await db.flush()

    metadata = get_model_metadata()
    if not metadata.get("model_available"):
        analysis.ml_status = "unavailable"
        await db.flush()
        logger.warning("ml.unavailable analysis=%s reason=model_missing", analysis.id)
        return "unavailable"

    try:
        texts = [c.normalized_text or c.original_text for c in clauses]
        results = run_ml_analysis_for_texts(texts)
    except Exception:  # noqa: BLE001 - degrade gracefully, never fabricate
        logger.exception("ml.inference_failed analysis=%s", analysis.id)
        analysis.ml_status = "failed"
        await db.flush()
        return "failed"

    # Idempotent re-run: replace this attempt's previous predictions.
    await db.execute(
        delete(ClausePrediction).where(ClausePrediction.analysis_id == analysis.id)
    )

    for clause, result in zip(clauses, results, strict=False):
        prediction = result["prediction"]
        top = prediction.get("top_candidate") or {}
        db.add(
            ClausePrediction(
                document_id=document.id,
                analysis_id=analysis.id,
                clause_id=clause.id,
                page_number=clause.page_number,
                predicted_labels_json=json.dumps(prediction.get("labels", [])),
                entities_json=json.dumps(result["entities"]),
                restriction_json=json.dumps(result["restriction"]),
                top_label=top.get("label"),
                top_probability=top.get("probability"),
                review_required=bool(prediction.get("review_required", True)),
                model_name=metadata["model_name"],
                model_version=metadata["model_version"],
                inference_method="tfidf_logreg+regex_entities",
            )
        )
    analysis.ml_status = "completed"
    await db.flush()
    logger.info(
        "ml.completed analysis=%s clauses=%d model=%s",
        analysis.id,
        len(clauses),
        metadata["model_version"],
    )
    return "completed"


async def run_ml_analysis_task(analysis_id: str, document_id: str) -> None:
    """Background-task entry point for POST /run-ml-analysis."""
    from app.database.session import async_session

    async with async_session() as db:
        document = await db.get(Document, document_id)
        analysis = await db.get(Analysis, analysis_id)
        if document is None or analysis is None:
            return
        await run_ml_analysis(db, document=document, analysis=analysis)
        await db.commit()
