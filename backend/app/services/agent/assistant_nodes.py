"""Assistant-graph nodes (Step 9 §5 scenarios 2–5).

Decomposes the Step 8 `answer_question` flow into retrieve → validate →
compose → persist nodes over the SAME service functions
(`prepare_for_conversation`, `compose_from_prepared`,
`persist_exchange`). The PreparedAnswer/Draft objects are process-local
(registry keyed by run_id); only ID references enter checkpointed
state. If the process restarts mid-message, nodes re-prepare
deterministically from the database — retrieval is a pure function of
stored clauses, so results are identical.
"""

import json
import logging
import time
from datetime import datetime, timezone

from sqlalchemy import select

from app.core.exceptions import ApiError
from app.database.models.agent_run import AgentRun
from app.database.models.assistant_conversation import AssistantConversation, AssistantMessage
from app.database.session import async_session
from app.services.agent import events as agent_events
from app.services.agent.nodes import graph_node
from app.services.agent.state import AgentState
from app.services.assistant import (
    AnswerDraft,
    PreparedAnswer,
    compose_from_prepared,
    persist_exchange,
    prepare_for_conversation,
)

logger = logging.getLogger("policylens.agent.assistant_nodes")

_PREPARED: dict[str, PreparedAnswer] = {}
_DRAFTS: dict[str, AnswerDraft] = {}


def stash_prepared(run_id: str, prepared: PreparedAnswer) -> None:
    _PREPARED[run_id] = prepared


def drop_run_cache(run_id: str) -> None:
    _PREPARED.pop(run_id, None)
    _DRAFTS.pop(run_id, None)


@graph_node("validate_access")
async def validate_access(state: AgentState) -> dict:
    user_id = state.get("user_id")
    conversation_id = state.get("conversation_id")
    if not user_id or not conversation_id or not state.get("user_question"):
        raise ApiError(422, "validation_error", agent_events.safe_message("validation_error"))
    async with async_session() as db:
        conversation = await db.get(AssistantConversation, conversation_id)
        if conversation is None or conversation.user_id != user_id:
            raise ApiError(404, "not_found", agent_events.safe_message("not_found"))
        return {
            "document_id": conversation.document_id,
            "analysis_id": conversation.analysis_id,
        }


@graph_node("load_conversation")
async def load_conversation(state: AgentState) -> dict:
    async with async_session() as db:
        messages = list(
            (
                await db.scalars(
                    select(AssistantMessage)
                    .where(AssistantMessage.conversation_id == state["conversation_id"])
                    .order_by(AssistantMessage.created_at.desc())
                    .limit(50)
                )
            ).all()
        )
    last_intent = None
    for msg in messages:  # newest first
        if msg.role == "assistant" and msg.intent:
            last_intent = msg.intent
            break
    return {
        "conversation_context": {
            "last_intent": last_intent,
            "message_count": len(messages),
        }
    }


async def _get_prepared(state: AgentState) -> PreparedAnswer:
    run_id = state["run_id"]
    if run_id in _PREPARED:
        return _PREPARED[run_id]
    async with async_session() as db:
        conversation = await db.get(AssistantConversation, state["conversation_id"])
        last_intent = (state.get("conversation_context") or {}).get("last_intent")
        prepared = await prepare_for_conversation(
            db,
            conversation=conversation,
            question=state["user_question"],
            last_intent=last_intent,
            language=state.get("language") or getattr(conversation, "language", None) or "en",
        )
    _PREPARED[run_id] = prepared
    return prepared


@graph_node("retrieve_evidence")
async def retrieve_evidence(state: AgentState) -> dict:
    async with async_session() as db:
        conversation = await db.get(AssistantConversation, state["conversation_id"])
        last_intent = (state.get("conversation_context") or {}).get("last_intent")
        prepared = await prepare_for_conversation(
            db,
            conversation=conversation,
            question=state["user_question"],
            last_intent=last_intent,
            language=state.get("language") or getattr(conversation, "language", None) or "en",
        )
    _PREPARED[state["run_id"]] = prepared
    return {
        "retrieved_evidence_refs": [
            {"clause_id": e.get("clause_id"), "page_number": e.get("page_number")}
            for e in prepared.evidence
        ],
        "evidence_guard": prepared.guard_outcome,
        "intent": prepared.intent,
    }


@graph_node("validate_evidence")
async def validate_evidence(state: AgentState) -> dict:
    prepared = await _get_prepared(state)
    if prepared.guard_outcome == "not_found":
        status = "not_found"
    elif prepared.early_draft is not None:
        status = prepared.early_draft.evidence_status
    elif prepared.conflicting:
        status = "conflicting"
    elif prepared.low_confidence:
        status = "partially_supported"
    else:
        status = "explicitly_stated"
    return {
        "evidence_status": status,
        "evidence_validation": {
            "guard": prepared.guard_outcome,
            "conflicting": prepared.conflicting,
            "evidence_refs": len(prepared.evidence),
        },
    }


@graph_node("compose_answer")
async def compose_answer(state: AgentState) -> dict:
    prepared = await _get_prepared(state)
    draft = await compose_from_prepared(
        prepared, state["user_question"],
        language=state.get("language") or "en",
    )
    _DRAFTS[state["run_id"]] = draft
    return {
        "llm_response": {
            "content": draft.direct_answer,
            "explanation": draft.explanation,
            "limitations": draft.limitations,
            "evidence_status": draft.evidence_status,
            "intent": draft.intent,
            "method": draft.explanation_method,
            "language": draft.language,
            "translation_status": draft.translation_status,
        },
        "evidence_status": draft.evidence_status,
        "intent": draft.intent,
    }


async def _find_persisted_exchange(conversation_id: str, run_id: str):
    """Idempotency lookup: an exchange already persisted for this run."""
    marker = f'"agent_run_id": "{run_id}"'
    async with async_session() as db:
        candidates = list(
            (
                await db.scalars(
                    select(AssistantMessage)
                    .where(
                        AssistantMessage.conversation_id == conversation_id,
                        AssistantMessage.role == "assistant",
                    )
                    .order_by(AssistantMessage.created_at.desc())
                    .limit(10)
                )
            ).all()
        )
        assistant_msg = None
        for cand in candidates:
            try:
                meta = json.loads(cand.metadata_json or "{}")
            except ValueError:
                continue
            if meta.get("agent_run_id") == run_id or marker in (cand.metadata_json or ""):
                assistant_msg = cand
                break
        if assistant_msg is None:
            return None
        user_msg = await db.scalar(
            select(AssistantMessage)
            .where(
                AssistantMessage.conversation_id == conversation_id,
                AssistantMessage.role == "user",
                AssistantMessage.created_at <= assistant_msg.created_at,
            )
            .order_by(AssistantMessage.created_at.desc())
            .limit(1)
        )
        # Detach ids before session closes
        return (user_msg.id if user_msg else None, assistant_msg.id)


@graph_node("persist_messages")
async def persist_messages(state: AgentState) -> dict:
    run_id = state["run_id"]
    found = await _find_persisted_exchange(state["conversation_id"], run_id)
    if found and found[1]:
        drop_run_cache(run_id)
        return {
            "assistant_user_message_id": found[0],
            "assistant_message_id": found[1],
            "final_status": "completed",
        }

    prepared = await _get_prepared(state)
    draft = _DRAFTS.get(run_id)
    if draft is None:
        saved = state.get("llm_response") or {}
        draft = AnswerDraft(
            direct_answer=saved.get("content", ""),
            explanation=saved.get("explanation", ""),
            evidence_status=saved.get("evidence_status", "explicitly_stated"),
            intent=saved.get("intent"),
            evidence=prepared.evidence,
            limitations=saved.get("limitations", []),
            explanation_method=saved.get("method", "template_assistant"),
            language=saved.get("language", state.get("language") or "en"),
            translation_status=saved.get("translation_status", "source"),
        )

    async with async_session() as db:
        conversation = await db.get(AssistantConversation, state["conversation_id"])
        run_row = await db.get(AgentRun, run_id)
        elapsed = 0.0
        if run_row is not None and run_row.created_at is not None:
            created = run_row.created_at
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
            elapsed = max((datetime.now(timezone.utc) - created).total_seconds(), 0.0)
        user_msg, assistant_msg = await persist_exchange(
            db,
            conversation=conversation,
            question=state["user_question"],
            draft=draft,
            prepared=prepared,
            started=time.monotonic() - elapsed,
            run_id=run_id,
            language=state.get("language") or getattr(conversation, "language", None) or "en",
        )
        await db.commit()
        user_id_str, assistant_id_str = user_msg.id, assistant_msg.id
    drop_run_cache(run_id)
    return {
        "assistant_user_message_id": user_id_str,
        "assistant_message_id": assistant_id_str,
        "final_status": "completed",
    }


def route_to(next_node: str):
    def _route(state: AgentState) -> str:
        return "error_handler" if state.get("failed_node") else next_node

    return _route
