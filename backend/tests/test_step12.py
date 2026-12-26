"""Step 12 tests: MCP email integration (§12).

Functional: preview/confirm/send lifecycle, recipient/report
validation, missing report, confirmation required/expired/reused,
provider auth/timeout/rejection mapping, duplicate-send prevention,
oversized/invalid attachments. Webhooks: valid/signed, invalid
signature, duplicate event, bounce, failure. Security: cross-user
denial everywhere, recipient manipulation, token misuse, MCP gating.
The provider HTTP transport is mocked (no real mail is ever sent in
tests); unconfigured-provider behaviour is asserted honestly.
"""

import asyncio
import base64
import hashlib
import hmac
import json
import time
import uuid
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select, update

from tests.conftest import register_user  # noqa: F401
from tests.test_step8 import _upload_run, rich_policy

from app.core.config import get_settings
from app.core.exceptions import ApiError
from app.database.base import utcnow
from app.database.models.email_delivery import EmailDelivery
from app.database.models.report import Report
from app.database.session import async_session
from app.services import email_service
from mcp_server.tools import delivery_tools, report_tools

from tests.conftest import mcp_memory_client
from mcp_server import auth as mcp_auth
from mcp_server.server import create_mcp_server

SERVER = create_mcp_server()


async def _ready_report(client):
    """User + completed analysis + one ready full report."""
    user = await register_user(client)
    document_id, _ = await _upload_run(client, user["headers"], rich_policy())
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
    assert meta["data"]["status"] == "ready"
    return user, document_id, report_id


def _mock_provider(monkeypatch, *, status=200, body=None, exc=None, calls=None):
    settings = get_settings()
    monkeypatch.setattr(settings, "resend_api_key", "re_test_key")

    async def fake(payload):
        if calls is not None:
            calls.append(payload)
        if exc is not None:
            raise exc
        return status, (body if body is not None else {"id": "re_test_msg_1"})

    monkeypatch.setattr(email_service, "_post_to_provider", fake)


async def _preview_confirm(user_id, report_id, recipient="person@example.com", **kw):
    async with async_session() as db:
        preview = await email_service.preview_email(
            db, user_id=user_id, report_id=report_id, recipient_email=recipient, **kw
        )
        await email_service.confirm_email(
            db, user_id=user_id, confirmation_token=preview["confirmation_token"]
        )
    return preview


@pytest.mark.asyncio
async def test_preview_confirm_send_happy_path(client, monkeypatch):
    """Valid recipient + ready report → provider acceptance; token single-use."""
    user, _doc, report_id = await _ready_report(client)
    calls: list = []
    _mock_provider(monkeypatch, calls=calls)
    headers = user["headers"]

    prev = await client.post(
        "/api/v1/email/preview", headers=headers,
        json={"report_id": report_id, "recipient_email": "person@example.com",
              "subject": "Your policy report", "message": "Hi, see attached."},
    )
    assert prev.status_code == 201, prev.text
    token = prev.json()["confirmation_token"]
    assert prev.json()["preview"]["attachment_filename"].endswith(".pdf")
    assert prev.json()["preview"]["attachment_size_bytes"] > 1000

    # Send before confirm → refused.
    early = await client.post("/api/v1/email/send", headers=headers,
                              json={"confirmation_token": token})
    assert early.status_code == 409 and early.json()["code"] == "confirmation_required"

    conf = await client.post("/api/v1/email/confirm", headers=headers,
                             json={"confirmation_token": token})
    assert conf.status_code == 200, conf.text
    assert conf.json()["status"] == "pending_confirmation"

    sent = await client.post("/api/v1/email/send", headers=headers,
                             json={"confirmation_token": token})
    assert sent.status_code == 200, sent.text
    data = sent.json()
    assert data["status"] == "accepted_by_provider"
    assert data["provider_message_id"] == "re_test_msg_1"

    # Provider payload: correct recipient/subject and real PDF attachment.
    assert len(calls) == 1
    payload = calls[0]
    assert payload["to"] == ["person@example.com"]
    assert payload["subject"] == "Your policy report"
    assert "Hi, see attached." in payload["text"]
    pdf_bytes = base64.b64decode(payload["attachments"][0]["content"])
    assert pdf_bytes.startswith(b"%PDF-")

    # Token reuse is refused (duplicate-send prevention).
    again = await client.post("/api/v1/email/send", headers=headers,
                              json={"confirmation_token": token})
    assert again.status_code == 409 and again.json()["code"] == "confirmation_already_used"
    assert len(calls) == 1

    # History shows the accepted delivery.
    listing = await client.get(f"/api/v1/email/deliveries?report_id={report_id}",
                               headers=headers)
    assert listing.status_code == 200
    assert any(d["id"] == data["id"] and d["status"] == "accepted_by_provider"
               for d in listing.json())


@pytest.mark.asyncio
async def test_unconfigured_provider_records_failure(client, monkeypatch):
    """No RESEND_API_KEY → honest provider_not_configured, delivery failed."""
    user, _doc, report_id = await _ready_report(client)
    monkeypatch.setattr(get_settings(), "resend_api_key", "")
    preview = await _preview_confirm(user["user_id"], report_id)

    async with async_session() as db:
        with pytest.raises(ApiError) as excinfo:
            await email_service.send_email(
                db, user_id=user["user_id"],
                confirmation_token=preview["confirmation_token"],
            )
    assert excinfo.value.code == "provider_not_configured"
    assert excinfo.value.status_code == 503

    async with async_session() as db:
        delivery = await db.get(EmailDelivery, preview["delivery_id"])
    assert delivery.status == "failed"
    assert delivery.failure_reason == "provider_not_configured"


@pytest.mark.asyncio
async def test_provider_error_mapping(client, monkeypatch):
    """Auth failure / timeout / rejection map to failed deliveries."""
    user, _doc, report_id = await _ready_report(client)
    uid = user["user_id"]

    scenarios = [
        (401, {"name": "invalid_api_key"}, None, "provider_auth_failed"),
        (422, {"name": "invalid_recipient"}, None, "provider_rejected"),
        (200, None, httpx.ReadTimeout("swap"), "provider_timeout"),
    ]
    for status, body, exc, expected_code in scenarios:
        _mock_provider(monkeypatch, status=status, body=body, exc=exc)
        preview = await _preview_confirm(uid, report_id)
        async with async_session() as db:
            with pytest.raises(ApiError) as excinfo:
                await email_service.send_email(
                    db, user_id=uid,
                    confirmation_token=preview["confirmation_token"],
                )
        assert excinfo.value.code == expected_code, (status, excinfo.value)
        async with async_session() as db:
            delivery = await db.get(EmailDelivery, preview["delivery_id"])
        assert delivery.status == "failed" and delivery.failure_reason == expected_code


@pytest.mark.asyncio
async def test_confirmation_expiry(client):
    """Expired tokens cannot be confirmed or used."""
    user, _doc, report_id = await _ready_report(client)
    async with async_session() as db:
        preview = await email_service.preview_email(
            db, user_id=user["user_id"], report_id=report_id,
            recipient_email="person@example.com",
        )
        token_hash = email_service.hash_confirmation_token(preview["confirmation_token"])
        await db.execute(
            update(email_service.EmailConfirmation)
            .where(email_service.EmailConfirmation.token_hash == token_hash)
            .values(expires_at=utcnow() - timedelta(minutes=1))
        )
        await db.commit()
        with pytest.raises(ApiError) as excinfo:
            await email_service.confirm_email(
                db, user_id=user["user_id"],
                confirmation_token=preview["confirmation_token"],
            )
    assert excinfo.value.code == "confirmation_expired"


@pytest.mark.asyncio
async def test_preview_validation_errors(client):
    """Invalid recipient, missing report, not-ready report, bad file, oversize."""
    user, _doc, report_id = await _ready_report(client)
    uid, headers = user["user_id"], user["headers"]

    bad_email = await client.post(
        "/api/v1/email/preview", headers=headers,
        json={"report_id": report_id, "recipient_email": "not-an-email"},
    )
    assert bad_email.status_code == 422

    missing = await client.post(
        "/api/v1/email/preview", headers=headers,
        json={"report_id": str(uuid.uuid4()), "recipient_email": "p@example.com"},
    )
    assert missing.status_code == 404

    # Not-ready report row inserted directly.
    async with async_session() as db:
        pending = Report(
            document_id=_doc, analysis_id=None, owner_id=uid, status="pending",
            language="en", report_type="full", version=99, storage_key=None,
        )
        db.add(pending)
        await db.commit()
        pending_id = pending.id
    not_ready = await client.post(
        "/api/v1/email/preview", headers=headers,
        json={"report_id": pending_id, "recipient_email": "p@example.com"},
    )
    assert not_ready.status_code == 409
    assert not_ready.json()["code"] == "report_not_ready"


@pytest.mark.asyncio
async def test_oversized_and_invalid_attachment(client, monkeypatch):
    user, _doc, report_id = await _ready_report(client)
    headers = user["headers"]

    monkeypatch.setattr(get_settings(), "email_max_attachment_mb", 0)
    too_big = await client.post(
        "/api/v1/email/preview", headers=headers,
        json={"report_id": report_id, "recipient_email": "p@example.com"},
    )
    assert too_big.status_code == 422
    assert too_big.json()["code"] == "attachment_too_large"
    monkeypatch.setattr(get_settings(), "email_max_attachment_mb", 10)

    # Corrupt the stored bytes → invalid_report_file at preview.
    async with async_session() as db:
        report = await db.get(Report, report_id)
        path = email_service.storage_service.resolve_stored_path(report.storage_key)
        original = path.read_bytes()
        path.write_bytes(b"NOT-A-PDF")
    try:
        corrupt = await client.post(
            "/api/v1/email/preview", headers=headers,
            json={"report_id": report_id, "recipient_email": "p@example.com"},
        )
        assert corrupt.status_code == 409
        assert corrupt.json()["code"] == "invalid_report_file"
    finally:
        path.write_bytes(original)


@pytest.mark.asyncio
async def test_idempotency_key_prevents_duplicate(client, monkeypatch):
    user, _doc, report_id = await _ready_report(client)
    calls: list = []
    _mock_provider(monkeypatch, calls=calls)
    headers = {**user["headers"], "Idempotency-Key": "send-123"}

    first = await _preview_confirm(user["user_id"], report_id)
    r1 = await client.post("/api/v1/email/send", headers=headers,
                           json={"confirmation_token": first["confirmation_token"]})
    assert r1.status_code == 200

    second = await _preview_confirm(user["user_id"], report_id)
    r2 = await client.post("/api/v1/email/send", headers=headers,
                           json={"confirmation_token": second["confirmation_token"]})
    assert r2.status_code == 200
    assert r2.json()["id"] == r1.json()["id"], "replay must return the original delivery"
    assert len(calls) == 1, "provider must be called exactly once"


def _sign(secret: str, event_id: str, timestamp: str, body: bytes) -> str:
    key = base64.b64decode(secret[len("whsec_"):]) if secret.startswith("whsec_") else secret.encode()
    signed = f"{event_id}.{timestamp}.".encode() + body
    return base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()


@pytest.mark.asyncio
async def test_webhook_lifecycle(client, monkeypatch):
    """Valid/invalid signatures, delivered/bounced/failed, duplicates."""
    user, _doc, report_id = await _ready_report(client)
    uid = user["user_id"]
    key = b"step12-webhook-test-key-32bytes!"
    secret = "whsec_" + base64.b64encode(key).decode()
    monkeypatch.setattr(get_settings(), "resend_webhook_secret", secret)
    _mock_provider(monkeypatch)

    async def accepted_delivery(message_id):
        preview = await _preview_confirm(uid, report_id)
        async with async_session() as db:
            # give this cycle a unique provider message id
            delivery = await email_service.send_email(
                db, user_id=uid, confirmation_token=preview["confirmation_token"]
            )
            delivery.provider_message_id = message_id
            await db.commit()
            return delivery.id

    async def fire(event_id, event_type, message_id, *, valid=True):
        body = json.dumps({
            "type": event_type,
            "data": {"email_id": message_id},
        }).encode()
        ts = str(int(time.time()))
        sig = _sign(secret, event_id, ts, body) if valid else "invalid"
        return await client.post(
            "/api/v1/email/webhooks/resend", content=body,
            headers={
                "svix-id": event_id, "svix-timestamp": ts,
                "svix-signature": f"v1,{sig}",
                "Content-Type": "application/json",
            },
        )

    d1 = await accepted_delivery("msg-delivered")
    resp = await fire("evt_1", "email.delivered", "msg-delivered")
    assert resp.status_code == 200, resp.text
    async with async_session() as db:
        row = await db.get(EmailDelivery, d1)
    assert row.status == "delivered" and row.delivered_at is not None

    dup = await fire("evt_1", "email.delivered", "msg-delivered")
    assert dup.status_code == 200 and dup.json()["duplicate"] is True

    bad = await fire("evt_2", "email.delivered", "msg-delivered", valid=False)
    assert bad.status_code == 401

    d2 = await accepted_delivery("msg-bounced")
    resp = await fire("evt_3", "email.bounced", "msg-bounced")
    assert resp.status_code == 200
    async with async_session() as db:
        row = await db.get(EmailDelivery, d2)
    assert row.status == "bounced"

    d3 = await accepted_delivery("msg-failed")
    resp = await fire("evt_4", "email.failed", "msg-failed")
    assert resp.status_code == 200
    async with async_session() as db:
        row = await db.get(EmailDelivery, d3)
    assert row.status == "failed" and row.failure_reason == "provider_failed_event"


@pytest.mark.asyncio
async def test_mcp_email_tool_gating(client, monkeypatch):
    """MCP: no token → confirmation_required; recipient manipulation refused;
    confirmed token + mocked provider → accepted envelope."""
    user, _doc, report_id = await _ready_report(client)
    uid = user["user_id"]
    _mock_provider(monkeypatch)

    token_ctx = mcp_auth.set_auth_context(uid)
    ctx = mcp_memory_client(SERVER)
    session_client = await ctx.__aenter__()
    try:
        await session_client.initialize()

        def env_of(result):
            if getattr(result, "structured_content", None):
                return result.structured_content
            return json.loads(result.content[0].text)

        no_token = env_of(await session_client.call_tool(
            "send_policy_report_email",
            {"report_id": report_id, "recipient_email": "person@example.com"},
        ))
        assert no_token["success"] is False
        assert no_token["error_code"] == "confirmation_required"

        preview = await _preview_confirm(uid, report_id)
        token = preview["confirmation_token"]

        manipulated = env_of(await session_client.call_tool(
            "send_policy_report_email",
            {"report_id": report_id, "recipient_email": "attacker@example.com",
             "confirmation_token": token},
        ))
        assert manipulated["success"] is False
        assert manipulated["error_code"] == "invalid_argument"

        sent = env_of(await session_client.call_tool(
            "send_policy_report_email",
            {"report_id": report_id, "recipient_email": "person@example.com",
             "confirmation_token": token},
        ))
        assert sent["success"] is True, sent
        assert sent["data"]["status"] == "accepted_by_provider"
    finally:
        await ctx.__aexit__(None, None, None)
        mcp_auth.reset_auth_context(token_ctx)


@pytest.mark.asyncio
async def test_langgraph_adapter_prepares_but_cannot_send(client):
    """§9: adapter can prepare a preview; it has no send/confirm tool."""
    from mcp_server.langgraph_adapter import build_user_mcp_tools

    user, _doc, report_id = await _ready_report(client)
    uid = user["user_id"]
    tools = build_user_mcp_tools(uid)
    names = {t.name for t in tools}
    assert "prepare_email_preview" in names
    assert "send_policy_report_email" not in names

    prep = next(t for t in tools if t.name == "prepare_email_preview")
    env = await prep.coroutine(report_id=report_id, recipient_email="person@example.com")
    assert env["success"] is True
    assert env["data"]["preview"]["recipient_email"] == "person@example.com"
    assert "confirm" in env["data"]["next_step"].lower()

    # The agent-prepared preview is unconfirmed: MCP send still refused.
    async with async_session() as db:
        delivery = await db.get(EmailDelivery, env["data"]["delivery_id"])
    assert delivery.status == "pending_confirmation"


@pytest.mark.asyncio
async def test_cross_user_email_security(client):
    """Cross-user: preview/confirm/list/get all denied without leakage."""
    user, _doc, report_id = await _ready_report(client)
    other = await register_user(client)
    preview = await _preview_confirm(user["user_id"], report_id)
    token = preview["confirmation_token"]
    delivery_id = preview["delivery_id"]

    denied_preview = await client.post(
        "/api/v1/email/preview", headers=other["headers"],
        json={"report_id": report_id, "recipient_email": "x@example.com"},
    )
    assert denied_preview.status_code == 404

    denied_confirm = await client.post(
        "/api/v1/email/confirm", headers=other["headers"],
        json={"confirmation_token": token},
    )
    assert denied_confirm.status_code == 404

    denied_get = await client.get(f"/api/v1/email/deliveries/{delivery_id}",
                                  headers=other["headers"])
    assert denied_get.status_code == 404

    other_list = await client.get("/api/v1/email/deliveries", headers=other["headers"])
    assert other_list.json() == []

    # Token misuse via MCP core as the other user → not found, no leak.
    env = await delivery_tools.send_policy_report_email(
        user_id=other["user_id"], report_id=report_id,
        recipient_email="person@example.com", confirmation_token=token,
    )
    assert env["success"] is False
    assert env["error_code"] == "resource_not_found"
    assert "person@example" not in json.dumps(env)
