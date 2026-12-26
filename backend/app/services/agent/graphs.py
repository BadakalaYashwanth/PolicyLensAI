"""Compile the analysis and assistant graphs (Step 9 §2, §5).

Both graphs share the typed AgentState and one DB-backed checkpointer.
Conditional edges implement the orchestration rule: never run a stage
whose results already exist.
"""

from langgraph.graph import END, START, StateGraph

from app.services.agent import assistant_nodes as an
from app.services.agent import nodes as n
from app.services.agent.checkpoint_saver import SqlAlchemyCheckpointSaver
from app.services.agent.state import AgentState

_saver: SqlAlchemyCheckpointSaver | None = None
_analysis_graph = None
_assistant_graph = None


def get_saver() -> SqlAlchemyCheckpointSaver:
    global _saver
    if _saver is None:
        _saver = SqlAlchemyCheckpointSaver()
    return _saver


def get_analysis_graph():
    global _analysis_graph
    if _analysis_graph is not None:
        return _analysis_graph
    g = StateGraph(AgentState)
    for name, fn in [
        ("validate_access", n.validate_access),
        ("check_status", n.check_status),
        ("extract_document", n.extract_document),
        ("ml_analysis", n.ml_analysis),
        ("hybrid_analysis", n.hybrid_analysis),
        ("presentation", n.presentation),
        ("verify_results", n.verify_results),
        ("load_existing", n.load_existing),
        ("persist_run", n.persist_run),
        ("error_handler", n.error_handler),
        ("final_response", n.final_response),
    ]:
        g.add_node(name, fn)

    stage_next = {
        "extract_document": "extract_document",
        "ml_analysis": "ml_analysis",
        "hybrid_analysis": "hybrid_analysis",
        "presentation": "presentation",
        "load_existing": "load_existing",
        "verify_results": "verify_results",
        "error_handler": "error_handler",
    }
    g.add_edge(START, "validate_access")
    # Statuses are loaded by check_status, so route there unconditionally
    # (unless validation itself failed).
    g.add_conditional_edges(
        "validate_access",
        lambda s: "error_handler" if s.get("failed_node") else "check_status",
        {"check_status": "check_status", "error_handler": "error_handler"},
    )
    g.add_conditional_edges("check_status", n.route_next, stage_next)
    g.add_conditional_edges("extract_document", n.route_next, stage_next)
    g.add_conditional_edges("ml_analysis", n.route_next, stage_next)
    g.add_conditional_edges("hybrid_analysis", n.route_next, stage_next)
    g.add_conditional_edges("presentation", n.route_next, stage_next)
    g.add_conditional_edges("load_existing", n.route_next, stage_next)
    g.add_conditional_edges(
        "verify_results", n.route_after_verify,
        {"error_handler": "error_handler", "persist_run": "persist_run"},
    )
    g.add_conditional_edges(
        "persist_run", n.route_after_persist,
        {"error_handler": "error_handler", "final_response": "final_response"},
    )
    g.add_edge("error_handler", END)
    g.add_edge("final_response", END)
    _analysis_graph = g.compile(checkpointer=get_saver())
    return _analysis_graph


def get_assistant_graph():
    global _assistant_graph
    if _assistant_graph is not None:
        return _assistant_graph
    g = StateGraph(AgentState)
    for name, fn in [
        ("validate_access", an.validate_access),
        ("load_conversation", an.load_conversation),
        ("retrieve_evidence", an.retrieve_evidence),
        ("validate_evidence", an.validate_evidence),
        ("compose_answer", an.compose_answer),
        ("persist_messages", an.persist_messages),
        ("error_handler", n.error_handler),
        ("final_response", n.final_response),
    ]:
        g.add_node(name, fn)

    g.add_edge(START, "validate_access")
    g.add_conditional_edges("validate_access", an.route_to("load_conversation"), {
        "load_conversation": "load_conversation", "error_handler": "error_handler"})
    g.add_conditional_edges("load_conversation", an.route_to("retrieve_evidence"), {
        "retrieve_evidence": "retrieve_evidence", "error_handler": "error_handler"})
    g.add_conditional_edges("retrieve_evidence", an.route_to("validate_evidence"), {
        "validate_evidence": "validate_evidence", "error_handler": "error_handler"})
    g.add_conditional_edges("validate_evidence", an.route_to("compose_answer"), {
        "compose_answer": "compose_answer", "error_handler": "error_handler"})
    g.add_conditional_edges("compose_answer", an.route_to("persist_messages"), {
        "persist_messages": "persist_messages", "error_handler": "error_handler"})
    g.add_conditional_edges("persist_messages", an.route_to("final_response"), {
        "final_response": "final_response", "error_handler": "error_handler"})
    g.add_edge("error_handler", END)
    g.add_edge("final_response", END)
    _assistant_graph = g.compile(checkpointer=get_saver())
    return _assistant_graph
