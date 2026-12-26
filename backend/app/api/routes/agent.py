"""Step 9 agent endpoints (owner-scoped; no internal graph state exposed)."""

import json

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.api.routes.assistant import _message_out, _owned_conversation
from app.core.exceptions import not_found
from app.database.models.agent_run import AgentRun
from app.database.models.user import User
from app.database.session import get_db
from app.schemas.agent import AgentEventOut, AgentRunOut, AgentStageOut
from app.schemas.assistant import SendMessageRequest, SendMessageResponse
from app.services import document_service
from app.services.agent import runner
from app.services.agent.state import (
    DISPLAY_STAGES,
    HYBRID_INTERNAL_STAGES,
    NODE_TO_DISPLAY_STAGE,
)
from app.services.assistant import _check_rate_limit, sanitize_question

router = APIRouter(prefix="/agent", tags=["agent"])


def _derive_stages(run: AgentRun, events: list[dict]) -> list[AgentStageOut]:
    completed_keys: set[str] = set()
    failed_keys: set[str] = set()
    for ev in events:
        stage_key = NODE_TO_DISPLAY_STAGE.get(ev.get("node", ""))
        if not stage_key:
            continue
        if ev.get("status") == "completed":
            completed_keys.add(stage_key)
            if ev.get("node") == "hybrid_analysis":
                completed_keys.update(HYBRID_INTERNAL_STAGES)
        elif ev.get("status") == "failed":
            failed_keys.add(stage_key)

    stages: list[AgentStageOut] = []
    running_assigned = False
    for key, label in DISPLAY_STAGES:
        if key in failed_keys and run.status == "failed":
            state = "failed"
        elif key in completed_keys:
            state = "completed"
        elif run.status in ("queued", "running") and not running_assigned:
            state = "running"
            running_assigned = True
        elif run.status == "interrupted" and not running_assigned and key not in completed_keys:
            # First not-completed stage is where the run stopped.
            state = "running"
            running_assigned = True
        else:
            state = "pending"
        stages.append(AgentStageOut(key=key, label=label, state=state))
    if run.status == "completed":
        for s in stages:
            s.state = "completed"
    return stages


def _run_out(run: AgentRun) -> AgentRunOut:
    try:
        raw_events = json.loads(run.events_json or "[]")
        if not isinstance(raw_events, list):
            raw_events = []
    except (TypeError, ValueError):
        raw_events = []
    events = [
        AgentEventOut(
            node=str(e.get("node", "")),
            label=str(e.get("label", e.get("node", ""))),
            status=str(e.get("status", "")),
            duration_ms=e.get("duration_ms") if isinstance(e.get("duration_ms"), int) else None,
            retries=int(e.get("retries") or 0),
        )
        for e in raw_events
        if isinstance(e, dict)
    ]
    return AgentRunOut(
        run_id=run.id,
        status=run.status,
        graph_name=run.graph_name,
        request_type=run.request_type,
        document_id=run.document_id,
        analysis_id=run.analysis_id,
        conversation_id=run.conversation_id,
        current_stage=run.current_stage,
        reused_existing=bool(run.reused_existing),
        error_message=run.error_message,
        stages=_derive_stages(run, raw_events),
        events=events,
        created_at=run.created_at.isoformat() if run.created_at else None,
        started_at=run.started_at.isoformat() if run.started_at else None,
        finished_at=run.finished_at.isoformat() if run.finished_at else None,
    )


async def _owned_run(db: AsyncSession, run_id: str, user_id: str) -> AgentRun:
    run = await db.scalar(
        select(AgentRun).where(AgentRun.id == run_id, AgentRun.user_id == user_id)
    )
    if run is None:
        raise not_found("Run")
    await runner.reconcile_run(db, run)
    return run


@router.post("/analyze/{document_id}", response_model=AgentRunOut, status_code=202)
async def analyze_document(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    document = await document_service.get_owned_document(
        db, document_id=document_id, owner_id=current_user.id
    )
    _ = document
    run = await runner.start_analysis_run(
        db, user_id=current_user.id, document_id=document_id
    )
    return _run_out(run)


@router.get("/runs", response_model=list[AgentRunOut])
async def list_runs(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    document_id: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    stmt = (
        select(AgentRun)
        .where(AgentRun.user_id == current_user.id)
        .order_by(AgentRun.created_at.desc())
    )
    if document_id:
        stmt = stmt.where(AgentRun.document_id == document_id)
    rows = await db.scalars(stmt.offset((page - 1) * page_size).limit(page_size))
    out = []
    for run in rows:
        await runner.reconcile_run(db, run)
        out.append(_run_out(run))
    return out


@router.get("/runs/{run_id}/status", response_model=AgentRunOut)
async def get_run_status(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    run = await _owned_run(db, run_id, current_user.id)
    return _run_out(run)


@router.get("/runs/{run_id}", response_model=AgentRunOut)
async def get_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    run = await _owned_run(db, run_id, current_user.id)
    return _run_out(run)


@router.post("/runs/{run_id}/resume", response_model=AgentRunOut, status_code=202)
async def resume_run(
    run_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    run = await runner.resume_run(db, user_id=current_user.id, run_id=run_id)
    return _run_out(run)


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=SendMessageResponse,
)
async def send_agent_message(
    conversation_id: str,
    payload: SendMessageRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Assistant question executed through the LangGraph assistant graph."""
    conversation = await _owned_conversation(db, conversation_id, current_user.id)
    _check_rate_limit(current_user.id)
    question = sanitize_question(payload.content)
    user_msg, assistant_msg = await runner.ask_via_graph(
        db,
        user_id=current_user.id,
        conversation=conversation,
        question=question,
    )
    return SendMessageResponse(
        user_message=_message_out(user_msg),
        assistant_message=_message_out(assistant_msg),
    )
