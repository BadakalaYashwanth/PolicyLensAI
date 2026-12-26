"""Run registry, structured node events, safe error mapping (Step 9 §10).

Events are appended to the `agent_runs` row (the user-visible record);
the LangGraph checkpoint state itself is never exposed via the API.
Event recording must never break a node — failures are swallowed with a
warning log.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone

from app.database.base import utcnow
from app.database.models.agent_run import AgentRun
from app.database.session import async_session
from app.services.agent.state import STAGE_LABELS

logger = logging.getLogger("policylens.agent")

# run_id -> background asyncio task (this process only)
ACTIVE_TASKS: dict[str, asyncio.Task] = {}

# Safe user-facing messages per internal error code. Never leak stack
# traces, credentials, prompts, or policy text in these strings.
SAFE_ERROR_MESSAGES: dict[str, str] = {
    "not_found": "We could not find that document or conversation.",
    "validation_error": "The request was not valid. Please check the details and try again.",
    "extraction_failed": "We could not read this document. Please try uploading a clearer PDF.",
    "processing_timeout": "Reading this document took too long. Please try again.",
    "invalid_pdf": "This file could not be read as a PDF policy document.",
    "ml_failed": "Clause identification had a problem; the rest of the analysis continued.",
    "hybrid_failed": "We could not finish evaluating this policy. Please try running the analysis again.",
    "unsupported_presented": "Some results did not have enough supporting evidence and were not shown.",
    "node_failed": "Something went wrong while processing. Please try again.",
    "assistant_failed": "The assistant could not answer right now. Please try again.",
    "analysis_not_eligible": "An analysis is already in progress for this document.",
}


def safe_message(code: str | None) -> str:
    return SAFE_ERROR_MESSAGES.get(code or "", SAFE_ERROR_MESSAGES["node_failed"])


def thread_id_for_run(user_id: str, run_id: str) -> str:
    """User-namespaced checkpoint thread: cross-user access is
    structurally impossible even if a thread id were guessed."""
    return f"user:{user_id}:run:{run_id}"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def record_event(
    run_id: str | None,
    node: str,
    status: str,
    duration_ms: int | None = None,
    retries: int = 0,
    detail: str | None = None,
) -> None:
    """Append a node event to the run record. Never raises."""
    if not run_id:
        return
    try:
        async with async_session() as db:
            run = await db.get(AgentRun, run_id)
            if run is None:
                return
            try:
                events = json.loads(run.events_json or "[]")
            except (TypeError, ValueError):
                events = []
            events.append({
                "node": node,
                "label": STAGE_LABELS.get(node, node),
                "status": status,
                "duration_ms": duration_ms,
                "retries": retries,
                "detail": detail,
                "at": now_iso(),
            })
            run.events_json = json.dumps(events)
            run.current_stage = STAGE_LABELS.get(node, node)
            run.updated_at = utcnow()
            await db.commit()
    except Exception:  # noqa: BLE001 - observability must not break execution
        logger.warning("agent.event_failed run=%s node=%s", run_id, node)


async def set_run_status(
    run_id: str | None,
    status: str,
    *,
    current_stage: str | None = None,
    error_message: str | None = None,
    finished: bool = False,
) -> None:
    """Update run row status fields. Never raises."""
    if not run_id:
        return
    try:
        async with async_session() as db:
            run = await db.get(AgentRun, run_id)
            if run is None:
                return
            run.status = status
            if current_stage:
                run.current_stage = current_stage
            if error_message:
                run.error_message = error_message
            run.updated_at = utcnow()
            if finished:
                run.finished_at = utcnow()
            await db.commit()
    except Exception:  # noqa: BLE001
        logger.warning("agent.status_failed run=%s status=%s", run_id, status)
