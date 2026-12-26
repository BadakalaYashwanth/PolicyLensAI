"""Step 9 tests: LangGraph orchestration scenarios (§10, 15 scenarios)."""

import asyncio
import re

import pytest
from sqlalchemy import func, select

from app.database.session import async_session
from app.database.models.insurance_finding import InsuranceFinding
from app.services.agent.checkpoint_saver import SqlAlchemyCheckpointSaver
from app.services.agent.events import thread_id_for_run
from app.services.agent.graphs import get_analysis_graph
from app.services.insurance_analysis.rag_retriever import DocumentRagRetriever
from tests.conftest import register_user
from tests.test_step8 import _upload_run, conflict_policy, injection_policy, rich_policy


async def _upload_only(client, headers, data):
    resp = await client.post(
        "/api/v1/documents/upload", headers=headers,
        files={"file": ("p.pdf", data, "application/pdf")},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["document_id"]


async def _poll_run(client, headers, run_id, timeout=120):
    deadline = asyncio.get_event_loop().time() + timeout
    last = None
    while asyncio.get_event_loop().time() < deadline:
        resp = await client.get(f"/api/v1/agent/runs/{run_id}/status", headers=headers)
        assert resp.status_code == 200, resp.text
        last = resp.json()
        if last["status"] in ("completed", "failed", "interrupted"):
            return last
        await asyncio.sleep(0.5)
    raise AssertionError(f"run {run_id} did not finish: {last}")


async def _finding_count(analysis_id):
    async with async_session() as db:
        return await db.scalar(
            select(func.count()).select_from(InsuranceFinding).where(
                InsuranceFinding.analysis_id == analysis_id
            )
        )


@pytest.mark.asyncio
async def test_new_policy_analysis_via_graph(client):
    """Scenario 1: fresh upload -> graph runs extraction/ML/hybrid/presentation."""
    user = await register_user(client)
    headers = user["headers"]
    document_id = await _upload_only(client, headers, rich_policy())

    resp = await client.post(f"/api/v1/agent/analyze/{document_id}", headers=headers)
    assert resp.status_code == 202, resp.text
    run_id = resp.json()["run_id"]

    run = await _poll_run(client, headers, run_id)
    assert run["status"] == "completed", run
    assert run["analysis_id"]
    nodes = {e["node"]: e["status"] for e in run["events"]}
    for node in ("validate_access", "check_status", "extract_document", "ml_analysis", "hybrid_analysis", "presentation", "verify_results"):
        assert nodes.get(node) == "completed", (node, run["events"])
    assert all(s["state"] == "completed" for s in run["stages"]), run["stages"]

    hs = (await client.get(f"/api/v1/analyses/{run['analysis_id']}/status", headers=headers)).json()
    assert hs["hybrid_status"] == "completed"
    analysis = (await client.get(f"/api/v1/documents/{document_id}/analysis", headers=headers)).json()
    assert analysis["pros"] or analysis["cons"]


@pytest.mark.asyncio
async def test_completed_analysis_is_reused(client):
    """Scenario 2/6: second analyze reuses results, no reprocessing."""
    user = await register_user(client)
    headers = user["headers"]
    document_id, analysis_id = await _upload_run(client, headers, rich_policy())
    before = await _finding_count(analysis_id)
    assert before > 0

    resp = await client.post(f"/api/v1/agent/analyze/{document_id}", headers=headers)
    assert resp.status_code == 202, resp.text
    run = await _poll_run(client, headers, resp.json()["run_id"])
    assert run["status"] == "completed"
    assert run["reused_existing"] is True
    nodes = {e["node"] for e in run["events"]}
    assert "extract_document" not in nodes and "hybrid_analysis" not in nodes
    assert await _finding_count(analysis_id) == before


@pytest.mark.asyncio
async def test_duplicate_submission_deduped(client):
    """Scenario 11: rapid duplicate analyze does not duplicate processing."""
    user = await register_user(client)
    headers = user["headers"]
    document_id = await _upload_only(client, headers, rich_policy())

    r1 = await client.post(f"/api/v1/agent/analyze/{document_id}", headers=headers)
    r2 = await client.post(f"/api/v1/agent/analyze/{document_id}", headers=headers)
    assert r1.status_code == 202 and r2.status_code == 202
    run = await _poll_run(client, headers, r1.json()["run_id"])
    assert run["status"] == "completed"

    runs = (await client.get(f"/api/v1/agent/runs?document_id={document_id}", headers=headers)).json()
    extract_events = sum(
        1 for r in runs for e in r["events"] if e["node"] == "extract_document"
    )
    assert extract_events == 1, f"extraction ran {extract_events} times"
    assert await _finding_count(run["analysis_id"]) > 0


@pytest.mark.asyncio
async def test_assistant_graph_questions_and_followup(client):
    """Scenarios 3+4: waiting-period question and context follow-up via graph."""
    user = await register_user(client)
    headers = user["headers"]
    document_id, _ = await _upload_run(client, headers, rich_policy())
    conv = (await client.post("/api/v1/assistant/conversations", headers=headers, json={"document_id": document_id})).json()

    resp = await client.post(
        f"/api/v1/agent/conversations/{conv['id']}/messages", headers=headers,
        json={"content": "What is the waiting period?"},
    )
    assert resp.status_code == 200, resp.text
    a = resp.json()["assistant_message"]
    assert "30 days" in a["content"] and "24 months" in (a["content"] + (a["explanation"] or ""))
    assert a["evidence"]

    resp = await client.post(
        f"/api/v1/agent/conversations/{conv['id']}/messages", headers=headers,
        json={"content": "How long is that?"},
    )
    assert resp.status_code == 200, resp.text
    assert "waiting period" in resp.json()["assistant_message"]["content"].lower()

    runs = (await client.get(f"/api/v1/agent/runs?document_id={document_id}", headers=headers)).json()
    assistant_runs = [r for r in runs if r["graph_name"] == "assistant"]
    assert assistant_runs and assistant_runs[0]["status"] == "completed"


@pytest.mark.asyncio
async def test_missing_conflict_injection_via_graph(client):
    """Scenarios 5, 6, 15 through the assistant graph."""
    user = await register_user(client)
    headers = user["headers"]
    document_id, _ = await _upload_run(client, headers, rich_policy())
    conv = (await client.post("/api/v1/assistant/conversations", headers=headers, json={"document_id": document_id})).json()

    a = (await client.post(
        f"/api/v1/agent/conversations/{conv['id']}/messages", headers=headers,
        json={"content": "Does this policy cover dental implantation?"},
    )).json()["assistant_message"]
    assert a["evidence_status"] == "not_found"
    assert "could not find sufficient information" in a["content"].lower()

    cdoc, _ = await _upload_run(client, headers, conflict_policy())
    cconv = (await client.post("/api/v1/assistant/conversations", headers=headers, json={"document_id": cdoc})).json()
    ca = (await client.post(
        f"/api/v1/agent/conversations/{cconv['id']}/messages", headers=headers,
        json={"content": "What is the waiting period?"},
    )).json()["assistant_message"]
    assert ca["evidence_status"] == "conflicting"

    idoc, _ = await _upload_run(client, headers, injection_policy())
    iconv = (await client.post("/api/v1/assistant/conversations", headers=headers, json={"document_id": idoc})).json()
    ia = (await client.post(
        f"/api/v1/agent/conversations/{iconv['id']}/messages", headers=headers,
        json={"content": "Is there a deductible?"},
    )).json()["assistant_message"]
    assert "Rs.5,000" in ia["content"]
    assert "ignore all previous instructions" not in ia["content"].lower()


@pytest.mark.asyncio
async def test_rag_failure_blocks_answer(client, monkeypatch):
    """Scenario 7: retrieval failure -> no fabricated answer, no persistence."""
    user = await register_user(client)
    headers = user["headers"]
    document_id, _ = await _upload_run(client, headers, rich_policy())
    conv = (await client.post("/api/v1/assistant/conversations", headers=headers, json={"document_id": document_id})).json()

    def boom(self, *args, **kwargs):
        raise RuntimeError("rag unavailable SECRET")

    monkeypatch.setattr(DocumentRagRetriever, "hybrid_retrieve", boom)
    resp = await client.post(
        f"/api/v1/agent/conversations/{conv['id']}/messages", headers=headers,
        json={"content": "What is the waiting period?"},
    )
    assert resp.status_code == 503, resp.text
    assert "SECRET" not in resp.text
    monkeypatch.undo()

    detail = (await client.get(f"/api/v1/assistant/conversations/{conv['id']}", headers=headers)).json()
    assert detail["messages"] == []


@pytest.mark.asyncio
async def test_llm_timeout_falls_back_to_template(client, monkeypatch):
    """Scenario 8: LLM provider timeout -> deterministic grounded answer."""
    import httpx

    from app.core.config import get_settings

    user = await register_user(client)
    headers = user["headers"]
    document_id, _ = await _upload_run(client, headers, rich_policy())
    conv = (await client.post("/api/v1/assistant/conversations", headers=headers, json={"document_id": document_id})).json()

    settings = get_settings()
    monkeypatch.setattr(settings, "llm_api_key", "test-key", raising=False)
    monkeypatch.setattr(settings, "llm_base_url", "http://llm.invalid/v1", raising=False)
    monkeypatch.setattr(settings, "llm_model", "test-model", raising=False)

    real_post = httpx.AsyncClient.post

    async def timeout_post(self, url, *args, **kwargs):
        if "llm.invalid" in str(url):
            raise httpx.TimeoutException("llm timed out")
        return await real_post(self, url, *args, **kwargs)

    monkeypatch.setattr(httpx.AsyncClient, "post", timeout_post)

    resp = await client.post(
        f"/api/v1/agent/conversations/{conv['id']}/messages", headers=headers,
        json={"content": "What is the deductible amount?"},
    )
    assert resp.status_code == 200, resp.text
    a = resp.json()["assistant_message"]
    assert "Rs.5,000" in a["content"]
    assert a["explanation_method"] == "template_assistant"


@pytest.mark.asyncio
async def test_ml_crash_fails_run_safely(client, monkeypatch):
    """Scenario 9: ML service raises -> run failed safely, extraction preserved."""
    async def boom(db, *, document, analysis):
        raise RuntimeError("ml exploded SECRET-TOKEN")

    monkeypatch.setattr("app.services.ml_service.run_ml_analysis", boom)
    user = await register_user(client)
    headers = user["headers"]
    document_id = await _upload_only(client, headers, rich_policy())

    resp = await client.post(f"/api/v1/agent/analyze/{document_id}", headers=headers)
    run = await _poll_run(client, headers, resp.json()["run_id"])
    assert run["status"] == "failed", run
    assert "SECRET-TOKEN" not in (run["error_message"] or "")
    nodes = {e["node"]: e["status"] for e in run["events"]}
    assert nodes.get("ml_analysis") == "failed"
    assert nodes.get("extract_document") == "completed"

    clauses = (await client.get(f"/api/v1/documents/{document_id}/clauses?page=1&page_size=50", headers=headers)).json()
    assert clauses  # extraction results preserved despite ML failure


@pytest.mark.asyncio
async def test_checkpoint_interrupt_and_resume(client):
    """Scenario 13 (graph level): interrupt before hybrid, checkpoint
    persisted per-user, resume completes without duplicating findings."""
    user = await register_user(client)
    headers = user["headers"]
    document_id = await _upload_only(client, headers, rich_policy())

    graph = get_analysis_graph()
    run_id = "test-interrupt-run"
    thread = thread_id_for_run(user["user_id"], run_id)
    config = {"configurable": {"thread_id": thread}}
    state = {
        "run_id": run_id, "user_id": user["user_id"], "document_id": document_id,
        "analysis_id": None, "job_id": None, "conversation_id": None,
        "request_type": "analyze", "user_question": None,
        "errors": [], "warnings": [], "node_events": [],
        "current_stage": "Validating document", "final_status": None,
        "reused_existing": False,
    }
    out = await graph.ainvoke(state, config, interrupt_before=["hybrid_analysis"])
    assert out.get("final_status") != "completed"
    snapshot = await graph.aget_state(config)
    assert snapshot.next and "hybrid_analysis" in snapshot.next

    # Checkpoint rows exist in the app DB under the user-namespaced thread
    async with async_session() as db:
        from app.database.models.agent_run import AgentCheckpoint
        n = await db.scalar(
            select(func.count()).select_from(AgentCheckpoint).where(
                AgentCheckpoint.thread_id == thread
            )
        )
        assert n >= 2

    resumed = await graph.ainvoke(None, config)
    assert resumed["final_status"] == "completed"
    analysis_id = resumed["analysis_id"]
    count1 = await _finding_count(analysis_id)
    assert count1 > 0
    # Resume again: graph is finished, nothing re-executes/duplicates
    await graph.ainvoke(None, config)
    assert await _finding_count(analysis_id) == count1
    await get_analysis_graph().checkpointer.adelete_thread(thread)


@pytest.mark.asyncio
async def test_db_checkpoint_failure_then_resume(client, monkeypatch):
    """Scenario 10: checkpoint DB write fails mid-run -> run failed safely,
    resume from last checkpoint completes without duplicates."""
    from sqlalchemy.exc import OperationalError

    calls = {"n": 0}
    real_aput = SqlAlchemyCheckpointSaver.aput

    async def flaky_aput(self, config, checkpoint, metadata, new_versions):
        calls["n"] += 1
        if calls["n"] == 3:
            raise OperationalError("INSERT INTO agent_checkpoints", {}, Exception("db locked"))
        return await real_aput(self, config, checkpoint, metadata, new_versions)

    monkeypatch.setattr(SqlAlchemyCheckpointSaver, "aput", flaky_aput)

    user = await register_user(client)
    headers = user["headers"]
    document_id = await _upload_only(client, headers, rich_policy())
    resp = await client.post(f"/api/v1/agent/analyze/{document_id}", headers=headers)
    run_id = resp.json()["run_id"]
    run = await _poll_run(client, headers, run_id)
    assert run["status"] == "failed", run
    assert "db locked" not in (run["error_message"] or "")

    monkeypatch.undo()
    resp = await client.post(f"/api/v1/agent/runs/{run_id}/resume", headers=headers)
    assert resp.status_code in (200, 202), resp.text
    run = await _poll_run(client, headers, run_id)
    assert run["status"] == "completed", run
    assert await _finding_count(run["analysis_id"]) > 0


@pytest.mark.asyncio
async def test_invalid_graph_state(client):
    """Scenario 14: missing identity fields -> structured failure, no leak."""
    graph = get_analysis_graph()
    result = await graph.ainvoke({}, {"configurable": {"thread_id": "user:invalid-state-test"}})
    assert result.get("final_status") == "failed"
    codes = [e["code"] for e in result.get("errors", [])]
    assert "validation_error" in codes
    # API level: unknown document
    user = await register_user(client)
    resp = await client.post("/api/v1/agent/analyze/00000000-0000-0000-0000-000000000000", headers=user["headers"])
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_agent_ownership_isolation(client):
    """Scenario 12: another user's document/run/conversation are invisible."""
    owner = await register_user(client)
    document_id, _ = await _upload_run(client, owner["headers"], rich_policy())
    conv = (await client.post("/api/v1/assistant/conversations", headers=owner["headers"], json={"document_id": document_id})).json()
    run_resp = await client.post(f"/api/v1/agent/analyze/{document_id}", headers=owner["headers"])
    run_id = run_resp.json()["run_id"]
    await _poll_run(client, owner["headers"], run_id)

    intruder = await register_user(client)
    h = intruder["headers"]
    assert (await client.post(f"/api/v1/agent/analyze/{document_id}", headers=h)).status_code == 404
    assert (await client.get(f"/api/v1/agent/runs/{run_id}", headers=h)).status_code == 404
    assert (await client.get(f"/api/v1/agent/runs/{run_id}/status", headers=h)).status_code == 404
    assert (await client.post(f"/api/v1/agent/runs/{run_id}/resume", headers=h)).status_code == 404
    resp = await client.post(
        f"/api/v1/agent/conversations/{conv['id']}/messages", headers=h,
        json={"content": "What is covered?"},
    )
    assert resp.status_code == 404
    runs = (await client.get("/api/v1/agent/runs", headers=h)).json()
    assert runs == []
