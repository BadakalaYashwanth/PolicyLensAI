"""Step 11 §11 verification: official MCP SDK client over real HTTP.

Registers a user via REST (port 8000), uploads the fictional fixture,
waits for analysis, then connects to the MCP server (port 8001,
Streamable HTTP + Bearer JWT) and exercises every tool, including a
cross-user denial. Output is written to
/home/user/screenshots/step11-mcp-client-log.txt.
Run with the backend venv python.
"""

import asyncio
import json
import sqlite3
import time
import uuid

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

REST = "http://127.0.0.1:8000/api/v1"
MCP_URL = "http://127.0.0.1:8001/mcp"
FIXTURE = "/tmp/pltest/step8-policy.pdf"
LOG = "/home/user/screenshots/step11-mcp-client-log.txt"
lines = []


def log(msg=""):
    lines.append(msg)
    print(msg, flush=True)


def env_of(result) -> dict:
    if getattr(result, "structured_content", None):
        return result.structured_content
    for block in result.content or []:
        text = getattr(block, "text", None)
        if text:
            return json.loads(text)
    return {"raw": str(result)[:500]}


async def mcp_session(token):
    streams = streamablehttp_client(
        MCP_URL, headers={"Authorization": f"Bearer {token}"}, timeout=60
    )
    read, write, _ = await streams.__aenter__()
    session = ClientSession(read, write)
    await session.__aenter__()
    await session.initialize()
    return streams, session


async def main():
    log("=== PolicyLens MCP client verification (official SDK, Streamable HTTP) ===")
    log(f"MCP endpoint: {MCP_URL}")
    async with httpx.AsyncClient(base_url=REST, timeout=120) as c:
        email = f"mcp11-{uuid.uuid4().hex[:8]}@example.com"
        r = await c.post("/auth/register", json={"email": email, "password": "mcp-password-123"})
        r.raise_for_status()
        token = r.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        log(f"Registered eval user: {email}")

        with open(FIXTURE, "rb") as fh:
            up = await c.post("/documents/upload", headers=headers,
                              files={"file": ("step8-policy.pdf", fh, "application/pdf")})
        document_id = up.json()["document_id"]
        await c.post(f"/documents/{document_id}/analyse", headers=headers)
        log(f"Uploaded fixture -> document {document_id}; analysis running...")
        analysis_id = None
        for _ in range(180):
            st = await c.get(f"/documents/{document_id}/status", headers=headers)
            body = st.json()
            if body.get("status") == "completed" or body.get("analysis_status") == "completed":
                break
            await asyncio.sleep(1.0)
        status = (await c.get(f"/documents/{document_id}/status", headers=headers)).json()
        analysis_id = status.get("analysis_id") or status.get("id")
        if not analysis_id:
            ana = (await c.get(f"/documents/{document_id}/analysis", headers=headers)).json()
            analysis_id = ana.get("analysisId") or ana.get("analysis_id") or ana.get("id")
        log(f"Analysis completed: {analysis_id}")

        other = await c.post("/auth/register",
                             json={"email": f"mcp11-other-{uuid.uuid4().hex[:6]}@example.com",
                                   "password": "mcp-password-456"})
        other_token = other.json()["access_token"]

    # A finding id for the evidence call (dev DB read-only lookup).
    db = sqlite3.connect("/home/user/backend/dev.db")
    row = db.execute(
        "SELECT id FROM analysis_findings WHERE analysis_id=? LIMIT 1", (analysis_id,)
    ).fetchone()
    finding_id = row[0] if row else None
    db.close()
    log(f"Sample finding id: {finding_id}")

    streams, session = await mcp_session(token)
    try:
        tools = await session.list_tools()
        log(f"\n-- list_tools: {len(tools.tools)} tools")
        for t in tools.tools:
            log(f"   * {t.name}  params={list(t.inputSchema.get('properties', {}).keys())}")

        async def call(name, args, label):
            result = await session.call_tool(name, args)
            env = env_of(result)
            log(f"\n-- {label}: {name}({json.dumps(args)[:110]})")
            log(f"   success={env.get('success')} tool={env.get('tool_name')}")
            if env.get("success"):
                data = env.get("data", {})
                preview = json.dumps(data, default=str)[:300]
                log(f"   data[:300]={preview}")
            else:
                log(f"   error_code={env.get('error_code')} retryable={env.get('retryable')}")
                log(f"   message={env.get('message')}")
            return env

        summary = await call("get_policy_summary", {"document_id": document_id},
                             "policy summary")
        assert summary["success"] and summary["data"]["overview"]["insurer"]

        findings = await call("get_policy_findings", {"document_id": document_id},
                              "findings (all groups)")
        assert findings["success"] and findings["data"]["pros"] and findings["data"]["cons"]

        waiting = await call("get_policy_findings",
                             {"document_id": document_id, "category": "waiting_periods"},
                             "findings filtered")
        assert waiting["success"]

        if finding_id:
            evidence = await call("get_policy_evidence",
                                  {"document_id": document_id, "finding_id": finding_id},
                                  "evidence by finding")
            assert evidence["success"] and evidence["data"]["original_text"]

        questions = await call("get_questions_to_ask", {"document_id": document_id},
                               "questions to ask")
        assert questions["success"] and questions["data"]["questions"]

        gen = await call("generate_policy_report",
                         {"document_id": document_id, "report_type": "full"},
                         "generate report")
        assert gen["success"]
        report_id = gen["data"]["report_id"]
        ready = None
        for _ in range(60):
            meta = env_of(await session.call_tool(
                "get_policy_report", {"report_id": report_id}))
            if meta.get("data", {}).get("status") == "ready":
                ready = meta
                break
            await asyncio.sleep(1.0)
        log(f"\n-- poll get_policy_report until ready: status="
            f"{ready['data']['status'] if ready else 'TIMEOUT'} "
            f"download_reference={ready['data'].get('download_reference') if ready else None}")
        assert ready and ready["data"]["download_reference"]

        email_env = await call("send_policy_report_email",
                               {"report_id": report_id,
                                "recipient_email": "person@example.com",
                                "subject": "Your policy report"},
                               "delivery contract (email)")
        assert email_env["error_code"] == "delivery_not_configured"

        wa_env = await call("send_policy_report_whatsapp",
                            {"report_id": report_id, "recipient_phone": "+919999999999"},
                            "delivery contract (whatsapp)")
        assert wa_env["error_code"] == "delivery_not_configured"
    finally:
        await session.__aexit__(None, None, None)
        await streams.__aexit__(None, None, None)

    # Cross-user denial with a second token (separate session).
    streams2, session2 = await mcp_session(other_token)
    try:
        denied = env_of(await session2.call_tool(
            "get_policy_summary", {"document_id": document_id}))
        log(f"\n-- cross-user get_policy_summary: success={denied.get('success')} "
            f"error_code={denied.get('error_code')}")
        assert denied["success"] is False and denied["error_code"] == "resource_not_found"
        assert "SampleCare" not in json.dumps(denied)
    finally:
        await session2.__aexit__(None, None, None)
        await streams2.__aexit__(None, None, None)

    log("\nALL MCP CLIENT CHECKS PASSED")
    with open(LOG, "w") as fh:
        fh.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    asyncio.run(main())
