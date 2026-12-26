"""Run lifecycle: create, background-execute, resume, reconcile (Step 9 §6–8).

- One active analysis run per user+document (duplicate submissions
  return the existing run instead of starting parallel work).
- Background execution via asyncio tasks tracked in-process; if the
  process dies mid-run, the run is reconciled to `interrupted` and can
  be resumed from its checkpoint.
- Checkpoint threads are pruned once a run completes successfully
  (retention: the run record + events remain as the audit trail;
  failed/interrupted threads are kept for resume).
"""

import asyncio
import logging

from sqlalchemy import select

from app.core.exceptions import ApiError
from app.database.base import utcnow
from app.database.models.agent_run import (
    GRAPH_ANALYSIS,
    GRAPH_ASSISTANT,
    AgentRun,
)
from app.database.models.analysis import Analysis
from app.database.models.assistant_conversation import AssistantConversation, AssistantMessage
from app.database.session import async_session
from app.services.agent import assistant_nodes as an
from app.services.agent import events as agent_events
from app.services.agent.events import ACTIVE_TASKS, thread_id_for_run
from app.services.agent.graphs import get_analysis_graph, get_assistant_graph, get_saver

logger = logging.getLogger("policylens.agent.runner")

_ACTIVE_STATUSES = ("queued", "running")


async def _create_run_row(
    db,
    *,
    user_id: str,
    document_id: str,
    analysis_id: str | None,
    conversation_id: str | None,
    graph_name: str,
    request_type: str,
) -> AgentRun:
    run = AgentRun(
        user_id=user_id,
        document_id=document_id,
        analysis_id=analysis_id,
        conversation_id=conversation_id,
        graph_name=graph_name,
        request_type=request_type,
        status="queued",
        current_stage="Validating document",
        events_json="[]",
    )
    db.add(run)
    await db.flush()
    return run


async def _find_active_run(db, *, user_id: str, document_id: str, graph_name: str) -> AgentRun | None:
    return await db.scalar(
        select(AgentRun)
        .where(
            AgentRun.user_id == user_id,
            AgentRun.document_id == document_id,
            AgentRun.graph_name == graph_name,
            AgentRun.status.in_(_ACTIVE_STATUSES),
        )
        .order_by(AgentRun.created_at.desc())
        .limit(1)
    )


async def start_analysis_run(db, *, user_id: str, document_id: str) -> AgentRun:
    """Dedupe-aware run creation; spawns background graph execution."""
    existing = await _find_active_run(
        db, user_id=user_id, document_id=document_id, graph_name=GRAPH_ANALYSIS
    )
    if existing is not None:
        return existing
    run = await _create_run_row(
        db,
        user_id=user_id,
        document_id=document_id,
        analysis_id=None,
        conversation_id=None,
        graph_name=GRAPH_ANALYSIS,
        request_type="analyze",
    )
    await db.commit()
    task = asyncio.create_task(_execute_analysis(run.id, user_id, document_id))
    ACTIVE_TASKS[run.id] = task
    task.add_done_callback(lambda _t, rid=run.id: ACTIVE_TASKS.pop(rid, None))
    return run


async def _execute_analysis(run_id: str, user_id: str, document_id: str) -> None:
    await agent_events.set_run_status(run_id, "running")
    async with async_session() as db:
        run = await db.get(AgentRun, run_id)
        if run is not None:
            run.started_at = utcnow()
            await db.commit()
    graph = get_analysis_graph()
    config = {"configurable": {"thread_id": thread_id_for_run(user_id, run_id)}}
    initial_state = {
        "run_id": run_id,
        "user_id": user_id,
        "document_id": document_id,
        "analysis_id": None,
        "job_id": None,
        "conversation_id": None,
        "request_type": "analyze",
        "user_question": None,
        "errors": [],
        "warnings": [],
        "node_events": [],
        "current_stage": "Validating document",
        "final_status": None,
        "reused_existing": False,
    }
    try:
        result = await graph.ainvoke(initial_state, config)
        await _finish_from_result(graph, config, run_id, user_id, result)
    except Exception:  # noqa: BLE001 - graph failures mapped to run record
        logger.exception("agent.run_crashed run=%s", run_id)
        await agent_events.set_run_status(
            run_id, "failed",
            error_message=agent_events.safe_message("node_failed"), finished=True,
        )


async def _finish_from_result(graph, config, run_id: str, user_id: str, result: dict) -> None:
    if result.get("final_status") == "completed":
        await _prune_thread(user_id, run_id)
        return
    # Stopped without completing: an interrupt leaves pending nodes in
    # the checkpoint (resumable); anything else is a failure.
    try:
        snapshot = await graph.aget_state(config)
        pending = bool(snapshot and snapshot.next)
    except Exception:  # noqa: BLE001
        pending = False
    if pending:
        await agent_events.set_run_status(run_id, "interrupted", finished=False)
    else:
        await agent_events.set_run_status(
            run_id, "failed",
            error_message=agent_events.safe_message("node_failed"), finished=True,
        )


async def _prune_thread(user_id: str, run_id: str) -> None:
    try:
        await get_saver().adelete_thread(thread_id_for_run(user_id, run_id))
    except Exception:  # noqa: BLE001 - pruning is best-effort retention
        logger.warning("agent.prune_failed run=%s", run_id)


async def reconcile_run(db, run: AgentRun) -> AgentRun:
    """A `running` run with no live task in this process was interrupted
    (e.g. process restart). Mark it resumable instead of spinning."""
    if run.status in _ACTIVE_STATUSES and run.id not in ACTIVE_TASKS:
        # A just-created run (queued, task about to spawn) is indistinguishable
        # here; only reconcile runs that actually started.
        if run.started_at is not None or run.status == "running":
            run.status = "interrupted"
            await db.commit()
            logger.info("agent.run_interrupted run=%s", run.id)
    return run


async def resume_run(db, *, user_id: str, run_id: str) -> AgentRun:
    run = await db.scalar(
        select(AgentRun).where(AgentRun.id == run_id, AgentRun.user_id == user_id)
    )
    if run is None:
        raise ApiError(404, "not_found", agent_events.safe_message("not_found"))
    await reconcile_run(db, run)
    if run.status not in ("interrupted", "failed"):
        raise ApiError(
            409, "run_not_resumable",
            "This run cannot be resumed in its current state.",
        )
    if run.id in ACTIVE_TASKS:
        return run
    run.status = "running"
    run.finished_at = None
    run.error_message = None
    await db.commit()
    graph = get_analysis_graph() if run.graph_name == GRAPH_ANALYSIS else get_assistant_graph()
    config = {"configurable": {"thread_id": thread_id_for_run(user_id, run.id)}}
    task = asyncio.create_task(_resume_execution(graph, run.id, user_id, config))
    ACTIVE_TASKS[run.id] = task
    task.add_done_callback(lambda _t, rid=run.id: ACTIVE_TASKS.pop(rid, None))
    return run


async def _resume_execution(graph, run_id: str, user_id: str, config) -> None:
    try:
        result = await graph.ainvoke(None, config)
        await _finish_from_result(graph, config, run_id, user_id, result)
    except Exception:  # noqa: BLE001
        logger.exception("agent.resume_crashed run=%s", run_id)
        await agent_events.set_run_status(
            run_id, "failed",
            error_message=agent_events.safe_message("node_failed"), finished=True,
        )


async def ask_via_graph(
    db,
    *,
    user_id: str,
    conversation: AssistantConversation,
    question: str,
) -> tuple[AssistantMessage, AssistantMessage]:
    """Run one assistant-graph invocation synchronously (questions are
    fast; the run row still records every node event)."""
    run = await _create_run_row(
        db,
        user_id=user_id,
        document_id=conversation.document_id,
        analysis_id=conversation.analysis_id,
        conversation_id=conversation.id,
        graph_name=GRAPH_ASSISTANT,
        request_type="question",
    )
    await db.commit()
    await agent_events.set_run_status(run.id, "running")
    async with async_session() as adb:
        run_row = await adb.get(AgentRun, run.id)
        if run_row is not None:
            run_row.started_at = utcnow()
            await adb.commit()

    graph = get_assistant_graph()
    config = {"configurable": {"thread_id": thread_id_for_run(user_id, run.id)}}
    initial_state = {
        "run_id": run.id,
        "user_id": user_id,
        "document_id": conversation.document_id,
        "analysis_id": conversation.analysis_id,
        "job_id": None,
        "conversation_id": conversation.id,
        "request_type": "question",
        "user_question": question,
        "language": getattr(conversation, "language", None) or "en",
        "errors": [],
        "warnings": [],
        "node_events": [],
        "current_stage": "Validating document",
        "final_status": None,
        "reused_existing": False,
    }
    try:
        result = await graph.ainvoke(initial_state, config)
    except Exception:  # noqa: BLE001 - never leak internals to the caller
        logger.exception("agent.assistant_graph_crashed run=%s", run.id)
        an.drop_run_cache(run.id)
        await agent_events.set_run_status(
            run.id, "failed",
            error_message=agent_events.safe_message("assistant_failed"), finished=True,
        )
        raise ApiError(503, "assistant_failed", agent_events.safe_message("assistant_failed"))
    an.drop_run_cache(run.id)
    if result.get("final_status") != "completed":
        raise ApiError(503, "assistant_failed", agent_events.safe_message("assistant_failed"))
    await _prune_thread(user_id, run.id)

    user_msg_id = result.get("assistant_user_message_id")
    assistant_msg_id = result.get("assistant_message_id")
    user_msg = await db.get(AssistantMessage, user_msg_id) if user_msg_id else None
    assistant_msg = await db.get(AssistantMessage, assistant_msg_id) if assistant_msg_id else None
    if user_msg is None or assistant_msg is None:
        raise ApiError(503, "assistant_failed", agent_events.safe_message("assistant_failed"))
    return user_msg, assistant_msg
