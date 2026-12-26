"""Step 11 tests: MCP server tools, auth, security, LangGraph adapter (§10).

Covers the 15 required scenarios: summary/findings/evidence/questions
retrieval, report metadata + generation, cross-user blocking,
invalid arguments, missing documents, database-unavailable envelope,
generation-failure status, unconfigured delivery contracts,
authentication failure (in-process + HTTP), and LangGraph tool access.
Fixtures are fictional documents/accounts only.
"""

import asyncio
import json
import uuid

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from tests.conftest import register_user  # noqa: F401  (sets test env first)
from tests.test_step8 import _upload_run, rich_policy

from app.database.models.extracted_clause import ExtractedClause
from app.database.models.finding import AnalysisFinding
from app.database.session import async_session

from mcp_server import auth as mcp_auth
from mcp_server.config import McpSettings
from mcp_server.dependencies import call_tool
from mcp_server.server import create_app, create_mcp_server
from mcp_server.tools import analysis_tools, policy_tools, report_tools
from mcp_server.tools.delivery_tools import (
    send_policy_report_email,
    send_policy_report_whatsapp,
)

from tests.conftest import mcp_memory_client

SERVER = create_mcp_server()


async def _setup(client):
    """Register a user and produce a completed analysis of the fixture."""
    user = await register_user(client)
    document_id, analysis_id = await _upload_run(client, user["headers"], rich_policy())
    return user, document_id, analysis_id


def _envelope(result) -> dict:
    """Extract the structured envelope from an MCP CallToolResult."""
    if getattr(result, "structured_content", None):
        return result.structured_content
    for block in result.content or []:
        text = getattr(block, "text", None)
        if text:
            return json.loads(text)
    raise AssertionError(f"no structured content in result: {result}")


async def _mcp_session(user_id: str):
    """Enter an in-memory MCP client session bound to one user.

    The auth contextvar must be set before the server task spawns;
    each user gets their own session.
    """
    token = mcp_auth.set_auth_context(user_id)
    ctx = mcp_memory_client(SERVER)
    client = await ctx.__aenter__()
    await client.initialize()
    return ctx, client, token


async def _close_session(ctx, token):
    try:
        await ctx.__aexit__(None, None, None)
    finally:
        mcp_auth.reset_auth_context(token)


@pytest.mark.asyncio
async def test_tools_discoverable_via_mcp_client(client):
    """Integration: client connects; all 8 tools discoverable with schemas."""
    user, _, _ = await _setup(client)
    ctx, session, token = await _mcp_session(user["user_id"])
    try:
        tools = await session.list_tools()
        names = {t.name for t in tools.tools}
        assert names == {
            "get_policy_summary", "get_policy_findings", "get_policy_evidence",
            "get_questions_to_ask", "get_policy_report", "generate_policy_report",
            "send_policy_report_email", "send_policy_report_whatsapp",
        }
        for t in tools.tools:
            schema = getattr(t, "input_schema", None) or getattr(t, "inputSchema", None)
            assert schema and schema.get("properties") is not None, t.name
            assert t.description
    finally:
        await _close_session(ctx, token)


@pytest.mark.asyncio
async def test_policy_summary_and_findings_via_client(client):
    """Scenarios 1–2: summary + findings return real saved backend data."""
    user, document_id, analysis_id = await _setup(client)
    ctx, session, token = await _mcp_session(user["user_id"])
    try:
        result = await session.call_tool(
            "get_policy_summary", {"document_id": document_id}
        )
        env = _envelope(result)
        assert env["success"] is True and env["tool_name"] == "get_policy_summary"
        data = env["data"]
        assert data["analysis_id"] == analysis_id
        assert data["overview"]["insurer"] == "SampleCare Insurance Ltd"
        assert data["analysis_status"]["extraction"] == "completed"
        assert data["finding_counts"]["pros"] >= 1

        result = await session.call_tool(
            "get_policy_findings", {"document_id": document_id}
        )
        env = _envelope(result)
        assert env["success"] is True
        data = env["data"]
        assert data["pros"] and data["cons"] and data["questions"]
        assert data["waiting_periods"] or data["exclusions"] or data["conditions"]
        sample = data["pros"][0]
        assert sample["excerpt"] and sample["page_number"] is not None
        assert sample["validation_status"] is not None

        filtered = _envelope(await session.call_tool(
            "get_policy_findings",
            {"document_id": document_id, "category": "waiting_periods"},
        ))
        assert filtered["success"] is True
        assert "waiting_periods" in filtered["data"]
    finally:
        await _close_session(ctx, token)


@pytest.mark.asyncio
async def test_evidence_by_finding_and_clause(client):
    """Scenario 3: evidence retrieval preserves original text + page refs."""
    user, document_id, analysis_id = await _setup(client)
    async with async_session() as db:
        finding = await db.scalar(
            select(AnalysisFinding).where(AnalysisFinding.analysis_id == analysis_id).limit(1)
        )
        clause = await db.scalar(
            select(ExtractedClause).where(ExtractedClause.analysis_id == analysis_id).limit(1)
        )
    assert finding and clause

    by_finding = await analysis_tools.get_policy_evidence(
        user_id=user["user_id"], document_id=document_id, finding_id=finding.id
    )
    assert by_finding["success"] is True
    assert by_finding["data"]["original_text"] == finding.supporting_excerpt
    assert by_finding["data"]["page_number"] == finding.page_number
    assert by_finding["data"]["related_findings"], "expected ≥1 related finding (itself)"

    by_clause = await analysis_tools.get_policy_evidence(
        user_id=user["user_id"], document_id=document_id, clause_id=clause.id
    )
    assert by_clause["success"] is True
    assert by_clause["data"]["original_text"] == clause.original_text
    assert by_clause["data"]["page_number"] == clause.page_number


@pytest.mark.asyncio
async def test_questions_to_ask(client):
    """Scenario 4: questions carry reasons, priorities and evidence."""
    user, document_id, _ = await _setup(client)
    env = await analysis_tools.get_questions_to_ask(
        user_id=user["user_id"], document_id=document_id
    )
    assert env["success"] is True
    questions = env["data"]["questions"]
    assert questions
    for q in questions:
        assert q["title"] and q["reason"] and q["priority"]
        assert q["excerpt"]  # supporting evidence preserved


@pytest.mark.asyncio
async def test_report_tools_roundtrip_and_dedupe(client):
    """Scenarios 5–6: generate → ready → metadata; duplicates coalesced."""
    user, document_id, _ = await _setup(client)
    uid = user["user_id"]

    gen = await report_tools.generate_policy_report(
        user_id=uid, document_id=document_id, report_type="full"
    )
    assert gen["success"] is True
    report_id = gen["data"]["report_id"]
    assert gen["data"]["status"] == "pending"
    assert gen["data"]["download_reference"] is None  # never before ready

    # In-flight duplicate is coalesced.
    again = await report_tools.generate_policy_report(
        user_id=uid, document_id=document_id, report_type="full"
    )
    assert again["data"]["report_id"] == report_id
    assert again["data"]["reused_existing"] is True

    for _ in range(60):
        meta = await report_tools.get_policy_report(user_id=uid, report_id=report_id)
        if meta["data"]["status"] in ("ready", "failed"):
            break
        await asyncio.sleep(0.5)
    assert meta["success"] is True
    assert meta["data"]["status"] == "ready", meta
    assert meta["data"]["download_reference"] == f"/api/v1/reports/{report_id}/download"
    assert meta["data"]["file_size_bytes"] > 1000

    # Ready duplicate is returned, not regenerated.
    third = await report_tools.generate_policy_report(
        user_id=uid, document_id=document_id, report_type="full"
    )
    assert third["data"]["report_id"] == report_id
    assert third["data"]["reused_existing"] is True

    # Explicit force creates a new version.
    forced = await report_tools.generate_policy_report(
        user_id=uid, document_id=document_id, report_type="full",
        force_new_version=True,
    )
    assert forced["data"]["report_id"] != report_id
    assert forced["data"]["version"] == meta["data"]["version"] + 1


@pytest.mark.asyncio
async def test_cross_user_access_blocked_everywhere(client):
    """Scenarios 7, 8, 15: another user sees nothing — no data, no leaks."""
    owner, document_id, analysis_id = await _setup(client)
    other = await register_user(client)
    gen = await report_tools.generate_policy_report(
        user_id=owner["user_id"], document_id=document_id, report_type="full"
    )
    report_id = gen["data"]["report_id"]
    for _ in range(60):
        meta = await report_tools.get_policy_report(
            user_id=owner["user_id"], report_id=report_id
        )
        if meta["data"]["status"] == "ready":
            break
        await asyncio.sleep(0.5)

    # Owner-confirmed token: another user presenting it must still be
    # denied without any data leakage (Step 12 confirmation binding).
    from app.services import email_service as email_svc

    async with async_session() as db:
        preview = await email_svc.preview_email(
            db, user_id=owner["user_id"], report_id=report_id,
            recipient_email="owner-recipient@example.com",
        )
        await email_svc.confirm_email(
            db, user_id=owner["user_id"],
            confirmation_token=preview["confirmation_token"],
        )

    attempts = [
        policy_tools.get_policy_summary(user_id=other["user_id"], document_id=document_id),
        policy_tools.get_policy_findings(user_id=other["user_id"], document_id=document_id),
        analysis_tools.get_questions_to_ask(user_id=other["user_id"], document_id=document_id),
        report_tools.get_policy_report(user_id=other["user_id"], report_id=report_id),
        report_tools.generate_policy_report(user_id=other["user_id"], document_id=document_id),
        send_policy_report_email(
            user_id=other["user_id"], report_id=report_id,
            recipient_email="owner-recipient@example.com",
            confirmation_token=preview["confirmation_token"],
        ),
    ]
    for coro in attempts:
        env = await coro
        assert env["success"] is False
        assert env["error_code"] == "resource_not_found", env
        assert "SampleCare" not in json.dumps(env)


@pytest.mark.asyncio
async def test_authentication_required_without_context(client):
    """Scenario 14 (in-process): no auth context → authentication_required."""
    _user, document_id, _ = await _setup(client)
    env = await call_tool(
        "get_policy_summary", policy_tools.get_policy_summary,
        document_id=document_id,
    )
    assert env["success"] is False
    assert env["error_code"] == "authentication_required"


@pytest.mark.asyncio
async def test_invalid_arguments_and_missing_document(client):
    """Scenarios 9–10: bad ids / combos rejected; unknown ids not found."""
    user, document_id, _ = await _setup(client)
    uid = user["user_id"]

    bad = await policy_tools.get_policy_summary(user_id=uid, document_id="not-a-uuid")
    assert bad["success"] is False and bad["error_code"] == "invalid_argument"

    missing = await policy_tools.get_policy_summary(
        user_id=uid, document_id=str(uuid.uuid4())
    )
    assert missing["success"] is False and missing["error_code"] == "resource_not_found"

    both = await analysis_tools.get_policy_evidence(
        user_id=uid, document_id=document_id,
        clause_id=str(uuid.uuid4()), finding_id=str(uuid.uuid4()),
    )
    assert both["success"] is False and both["error_code"] == "invalid_argument"

    neither = await analysis_tools.get_policy_evidence(
        user_id=uid, document_id=document_id
    )
    assert neither["success"] is False and neither["error_code"] == "invalid_argument"

    bad_category = await policy_tools.get_policy_findings(
        user_id=uid, document_id=document_id, category="definitely_missing_category"
    )
    assert bad_category["success"] is False
    assert bad_category["error_code"] == "invalid_argument"


@pytest.mark.asyncio
async def test_database_unavailable_envelope(client, monkeypatch):
    """Scenario 11: DB failure → structured retryable error, no internals."""
    user, document_id, _ = await _setup(client)

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def failing_session():
        raise OperationalError("SELECT", {}, Exception("connection refused"))
        yield  # pragma: no cover

    monkeypatch.setattr(policy_tools, "db_session", failing_session)
    env = await policy_tools.get_policy_summary(
        user_id=user["user_id"], document_id=document_id
    )
    assert env["success"] is False
    assert env["error_code"] == "database_unavailable"
    assert env["retryable"] is True
    assert "secret" not in env["message"] and "SELECT" not in env["message"]


@pytest.mark.asyncio
async def test_report_generation_failure_status(client, monkeypatch):
    """Scenario 12: renderer failure surfaces as status=failed, not a crash."""
    import app.services.report_service as rs

    monkeypatch.setattr(
        rs, "render_report", lambda data: (_ for _ in ()).throw(RuntimeError("boom"))
    )
    user, document_id, _ = await _setup(client)
    gen = await report_tools.generate_policy_report(
        user_id=user["user_id"], document_id=document_id, report_type="executive"
    )
    assert gen["success"] is True
    report_id = gen["data"]["report_id"]
    for _ in range(60):
        meta = await report_tools.get_policy_report(
            user_id=user["user_id"], report_id=report_id
        )
        if meta["data"]["status"] in ("ready", "failed"):
            break
        await asyncio.sleep(0.5)
    assert meta["data"]["status"] == "failed"
    assert meta["data"]["download_reference"] is None


@pytest.mark.asyncio
async def test_unconfigured_delivery_tools(client):
    """Scenario 13 (updated for Step 12): email now requires a confirmed
    confirmation token; with one, an unconfigured provider refuses
    honestly (`provider_not_configured`, nothing sent). WhatsApp follows
    the same pattern since Step 13."""
    from app.services import email_service as email_svc

    user, document_id, _ = await _setup(client)
    gen = await report_tools.generate_policy_report(
        user_id=user["user_id"], document_id=document_id, report_type="full"
    )
    report_id = gen["data"]["report_id"]
    for _ in range(60):
        meta = await report_tools.get_policy_report(
            user_id=user["user_id"], report_id=report_id
        )
        if meta["data"]["status"] == "ready":
            break
        await asyncio.sleep(0.5)

    # No token → confirmation_required (LLM cannot authorize sending).
    no_token = await send_policy_report_email(
        user_id=user["user_id"], report_id=report_id,
        recipient_email="person@example.com",
    )
    assert no_token["success"] is False
    assert no_token["error_code"] == "confirmation_required"

    # Preview (creates pending token) — still not confirmed → required.
    async with async_session() as db:
        preview = await email_svc.preview_email(
            db, user_id=user["user_id"], report_id=report_id,
            recipient_email="person@example.com",
        )
    token = preview["confirmation_token"]
    unconfirmed = await send_policy_report_email(
        user_id=user["user_id"], report_id=report_id,
        recipient_email="person@example.com", confirmation_token=token,
    )
    assert unconfirmed["error_code"] == "confirmation_required"

    # Confirmed, but no provider configured → honest refusal, recorded.
    async with async_session() as db:
        await email_svc.confirm_email(
            db, user_id=user["user_id"], confirmation_token=token
        )
    email_env = await send_policy_report_email(
        user_id=user["user_id"], report_id=report_id,
        recipient_email="person@example.com", confirmation_token=token,
    )
    assert email_env["success"] is False
    assert email_env["error_code"] == "provider_not_configured"
    assert "Nothing was sent" in email_env["message"]
    assert email_env["retryable"] is False

    # Step 13: WhatsApp is now real but confirmation-gated identically.
    wa_no_token = await send_policy_report_whatsapp(
        user_id=user["user_id"], report_id=report_id,
        recipient_phone="+919999999999",
    )
    assert wa_no_token["success"] is False
    assert wa_no_token["error_code"] == "confirmation_required"

    from app.services import whatsapp_service as wa_svc

    async with async_session() as db:
        wa_preview = await wa_svc.preview_whatsapp(
            db, user_id=user["user_id"], report_id=report_id,
            recipient_phone="+919999999999",
        )
        await wa_svc.confirm_whatsapp(
            db, user_id=user["user_id"],
            confirmation_token=wa_preview["confirmation_token"],
        )
    wa_env = await send_policy_report_whatsapp(
        user_id=user["user_id"], report_id=report_id,
        recipient_phone="+919999999999",
        confirmation_token=wa_preview["confirmation_token"],
    )
    assert wa_env["success"] is False
    assert wa_env["error_code"] == "provider_not_configured"

    bad_email = await send_policy_report_email(
        user_id=user["user_id"], report_id=report_id, recipient_email="nope"
    )
    assert bad_email["error_code"] == "invalid_argument"


@pytest.mark.asyncio
async def test_http_security_middleware(client):
    """Scenario 14 (HTTP): health open; 401 no/bad token; 429 + 413 limits.

    Runs a real uvicorn subprocess because the streamable-HTTP session
    manager requires ASGI lifespan (ASGITransport does not run it).
    """
    import asyncio as _asyncio
    import os
    import socket
    import sys

    user = await register_user(client)

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    code = (
        "import uvicorn; "
        "from mcp_server.config import McpSettings; "
        "from mcp_server.server import create_app; "
        f"uvicorn.run(create_app(McpSettings(rate_limit_per_minute=2, "
        f"max_body_bytes=2048, host='127.0.0.1', port={port})), "
        f"host='127.0.0.1', port={port}, log_level='warning')"
    )
    proc = await _asyncio.create_subprocess_exec(
        sys.executable, "-c", code,
        cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        env=os.environ.copy(),
        stdout=_asyncio.subprocess.DEVNULL,
        stderr=_asyncio.subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        async with httpx.AsyncClient(base_url=base, timeout=10) as hc:
            for _ in range(60):
                try:
                    health = await hc.get("/health")
                    break
                except httpx.ConnectError:
                    await _asyncio.sleep(0.5)
            else:
                raise AssertionError("MCP HTTP server did not start")
            assert health.status_code == 200 and health.json()["status"] == "ok"

            no_token = await hc.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
            assert no_token.status_code == 401, no_token.text
            assert no_token.json()["error_code"] == "authentication_required"

            bad_token = await hc.post(
                "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
                headers={"Authorization": "Bearer invalid-token"},
            )
            assert bad_token.status_code == 401

            headers = {"Authorization": f"Bearer {user['token']}"}
            first = await hc.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"}, headers=headers)
            assert first.status_code != 401, first.text
            second = await hc.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "ping"}, headers=headers)
            assert second.status_code != 401
            third = await hc.post("/mcp", json={"jsonrpc": "2.0", "id": 3, "method": "ping"}, headers=headers)
            assert third.status_code == 429, third.text
            assert third.json()["error_code"] == "rate_limited"

            big = await hc.post(
                "/mcp", content=b"x" * 5000, headers={**headers, "Content-Type": "application/json"}
            )
            # Size check runs before rate limiting in the middleware.
            assert big.status_code == 413, big.text
    finally:
        proc.terminate()
        try:
            await _asyncio.wait_for(proc.wait(), timeout=10)
        except _asyncio.TimeoutError:
            proc.kill()


@pytest.mark.asyncio
async def test_langgraph_adapter_scoped_tools(client):
    """§9: adapter exposes only permitted tools, bound to the caller's user."""
    from mcp_server.langgraph_adapter import build_user_mcp_tools

    user, document_id, _ = await _setup(client)
    other = await register_user(client)

    tools = build_user_mcp_tools(user["user_id"])
    names = {t.name for t in tools}
    assert "send_policy_report_email" not in names
    assert "send_policy_report_whatsapp" not in names
    assert "get_policy_summary" in names and "generate_policy_report" in names

    summary_tool = next(t for t in tools if t.name == "get_policy_summary")
    env = await summary_tool.coroutine(document_id=document_id)
    assert env["success"] is True and env["data"]["document_id"] == document_id

    other_tools = build_user_mcp_tools(other["user_id"])
    other_summary = next(t for t in other_tools if t.name == "get_policy_summary")
    denied = await other_summary.coroutine(document_id=document_id)
    assert denied["success"] is False
    assert denied["error_code"] == "resource_not_found"
