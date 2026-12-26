"""Typed LangGraph state (Step 9 §3).

Design rules:
- IDs and summaries only — never duplicated document text. Evidence is
  referenced by clause id + page; excerpts are re-read from the DB at
  compose time.
- `errors` / `warnings` / `node_events` use append reducers so parallel
  updates never clobber each other.
- Internal state is never serialised to API responses; the public run
  view is built from the `agent_runs` row (see schemas/agent.py).
"""

from typing import Annotated, TypedDict


def _append(left: list, right: list) -> list:
    return list(left or []) + list(right or [])


class AgentState(TypedDict, total=False):
    # Identity / routing
    run_id: str
    user_id: str
    document_id: str
    analysis_id: str | None
    job_id: str | None
    conversation_id: str | None
    request_type: str  # "analyze" | "question"
    user_question: str | None
    language: str | None  # Step 14: answer language (from conversation)

    # Pipeline statuses (mirrors of DB columns, cheap to checkpoint)
    document_status: str | None
    extraction_status: str | None
    ml_status: str | None
    hybrid_status: str | None

    # Stage-attempt guards (prevent routing loops when a stage completes
    # with a degraded status, e.g. ml_status="failed" warning path)
    ml_attempted: bool
    hybrid_attempted: bool
    presentation_exists: bool
    presentation_stage_done: bool
    intent: str | None

    # Summaries (counts/versions only, no clause text)
    ml_summary: dict | None
    rule_engine_results: dict | None
    evidence_validation: dict | None
    pros_count: int
    cons_count: int
    questions_count: int
    reused_existing: bool

    # Assistant-graph fields (references only)
    conversation_context: dict | None  # {last_intent, message_count}
    retrieved_evidence_refs: list[dict]  # [{clause_id, page_number}] — no excerpts
    evidence_guard: str | None  # "ok" | "not_found" | "field"
    evidence_status: str | None
    llm_response: dict | None  # composed draft summary (assistant graph)
    assistant_user_message_id: str | None
    assistant_message_id: str | None

    # Observability / failure
    errors: Annotated[list[dict], _append]
    warnings: Annotated[list[dict], _append]
    node_events: Annotated[list[dict], _append]
    failed_node: str | None
    current_stage: str
    final_status: str | None


# Friendly stage labels shown to users (Step 9 §9). Keys are internal
# node names; labels never expose implementation details.
STAGE_LABELS: dict[str, str] = {
    "validate_access": "Validating document",
    "check_status": "Validating document",
    "extract_document": "Reading policy information",
    "ml_analysis": "Identifying insurance clauses",
    "hybrid_analysis": "Evaluating policy conditions",
    "presentation": "Preparing results",
    "verify_results": "Validating findings",
    "load_existing": "Loading completed analysis",
    "persist_run": "Preparing results",
    "load_conversation": "Loading conversation",
    "retrieve_evidence": "Retrieving supporting evidence",
    "validate_evidence": "Validating findings",
    "compose_answer": "Generating explanations",
    "persist_messages": "Preparing results",
    "final_response": "Preparing results",
    "error_handler": "Finishing up",
}

# Ordered display stages for the analysis run view (frontend contract).
DISPLAY_STAGES: list[tuple[str, str]] = [
    ("validating", "Validating document"),
    ("reading", "Reading policy information"),
    ("identifying", "Identifying insurance clauses"),
    ("evaluating", "Evaluating policy conditions"),
    ("retrieving", "Retrieving supporting evidence"),
    ("validating_findings", "Validating findings"),
    ("explaining", "Generating explanations"),
    ("preparing", "Preparing results"),
]

# Node -> display-stage key (hybrid engine internally retrieves and
# explains, so its completion marks those stages done).
NODE_TO_DISPLAY_STAGE: dict[str, str] = {
    "validate_access": "validating",
    "check_status": "validating",
    "extract_document": "reading",
    "ml_analysis": "identifying",
    "hybrid_analysis": "evaluating",
    "retrieve_evidence": "retrieving",
    "validate_evidence": "validating_findings",
    "compose_answer": "explaining",
    "presentation": "preparing",
    "verify_results": "validating_findings",
    "load_existing": "preparing",
    "persist_run": "preparing",
    "persist_messages": "preparing",
    "load_conversation": "validating",
    "final_response": "preparing",
}

# Stages the hybrid engine node completes internally (rules + RAG +
# validation + explanation all happen inside run_hybrid_analysis).
HYBRID_INTERNAL_STAGES = ("retrieving", "validating_findings", "explaining")
