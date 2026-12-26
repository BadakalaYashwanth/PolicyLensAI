"""Step 13 tests: MCP WhatsApp integration (§13).

Functional: phone normalization/validation, preview/confirm/send
lifecycle (media upload then document message), missing/unauthorized
report, confirmation required/expired/reused, media-upload vs
message-submission failures, provider auth/timeout mapping,
duplicate-send prevention, oversized/invalid files, template mode.
Webhooks: GET verification, valid/invalid signature, duplicate
events, sent/delivered/read/failed. Security: cross-user denial,
recipient manipulation, token misuse, MCP gating, LangGraph boundary.

The Meta HTTP transports are mocked — no real WhatsApp message is
ever sent in tests; unconfigured-provider behaviour is asserted
honestly (`provider_not_configured`).
"""

import asyncio
import hashlib
import hmac
import json
import time
import uuid
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import update

from tests.conftest import register_user  # noqa: F401
from tests.test_step8 import _upload_run, rich_policy

from app.core.config import get_settings
from app.core.exceptions import ApiError
from app.database.base import utcnow
from app.database.models.report import Report
from app.database.models.whatsapp_delivery import WhatsAppDelivery
from app.database.session import async_session
from app.services import whatsapp_service
from mcp_server.tools import delivery_tools, report_tools

from tests.conftest import mcp_memory_client
from mcp_server import auth as mcp_auth
from mcp_server.server import create_mcp_server

SERVER = create_mcp_server()
PHONE = "+919876543210"
PHONE_DIGITS = "919876543210"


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


def _mock_meta(monkeypatch, *, upload_status=200, upload_body=None, upload_exc=None,
               msg_status=200, msg_body=None, msg_exc=None, calls=None):
    settings = get_settings()
    monkeypatch.setattr(settings, "whatsapp_access_token", "test-token")
    monkeypatch.setattr(settings, "whatsapp_phone_number_id", "1234567890")

    async def fake_upload(*, pdf_bytes, filename):
        if calls is not None:
            calls.append(("upload", filename, pdf_bytes))
        if upload_exc is not None:
            raise upload_exc
        return upload_status, (upload_body if upload_body is not None else {"id": "media_123"})

    async def fake_post(payload):
        if calls is not None:
            calls.append(("message", payload))
        if msg_exc is not None:
            raise msg_exc
        return msg_status, (
            msg_body if msg_body is not None else {"messages": [{"id": "wamid.TEST1"}]}
        )

    monkeypatch.setattr(whatsapp_service, "_upload_media_to_provider", fake_upload)
    monkeypatch.setattr(whatsapp_service, "_post_message_to_provider", fake_post)


async def _preview_confirm(user_id, report_id, phone=PHONE, **kw):
    async with async_session() as db:
        preview = await whatsapp_service.preview_whatsapp(
            db, user_id=user_id, report_id=report_id, recipient_phone=phone, **kw
        )
        await whatsapp_service.confirm_whatsapp(
            db, user_id=user_id, confirmation_token=preview["confirmation_token"]
        )
    return preview


# ---------------------------------------------------------------------------
# Phone validation (scenarios 1–2) — pure unit level
# ---------------------------------------------------------------------------


def test_phone_normalization_valid():
    cases = {
        "+919876543210": "919876543210",
        "+91 98765 43210": "919876543210",
        "0091-98765-43210": "919876543210",
        "+1 (415) 555-2671": "14155552671",
        "919876543210": "919876543210",
        "+44 20 7946 0958": "442079460958",
    }
    for raw, expected in cases.items():
        assert whatsapp_service.normalize_phone(raw) == expected, raw
        assert whatsapp_service.display_phone(expected) == "+" + expected


def test_phone_normalization_invalid():
    for raw in ["", "12345", "+91999", "abcdefghij", "+0123456789",
                "9876543210", "+91 98765 4321a", "0" * 16, "+" + "9" * 16]:
        with pytest.raises(ApiError) as excinfo:
            whatsapp_service.normalize_phone(raw)
        assert excinfo.value.status_code == 422, raw


# ---------------------------------------------------------------------------
# Happy path (scenarios 3, 12) + reuse refusal (8)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_preview_confirm_send_happy_path(client, monkeypatch):
    user, _doc, report_id = await _ready_report(client)
    calls: list = []
    _mock_meta(monkeypatch, calls=calls)
    headers = user["headers"]

    prev = await client.post(
        "/api/v1/whatsapp/preview", headers=headers,
        json={"report_id": report_id, "recipient_phone": "+91 98765 43210",
              "message": "Sharing your report."},
    )
    assert prev.status_code == 201, prev.text
    token = prev.json()["confirmation_token"]
    preview = prev.json()["preview"]
    assert preview["recipient_phone"] == PHONE
    assert preview["attachment_filename"].endswith(".pdf")
    assert preview["attachment_size_bytes"] > 1000

    # Send before confirm → refused.
    early = await client.post("/api/v1/whatsapp/send", headers=headers,
                              json={"confirmation_token": token})
    assert early.status_code == 409 and early.json()["code"] == "confirmation_required"

    conf = await client.post("/api/v1/whatsapp/confirm", headers=headers,
                             json={"confirmation_token": token})
    assert conf.status_code == 200, conf.text
    assert conf.json()["status"] == "pending_confirmation"

    sent = await client.post("/api/v1/whatsapp/send", headers=headers,
                             json={"confirmation_token": token})
    assert sent.status_code == 200, sent.text
    data = sent.json()
    assert data["status"] == "accepted_by_provider"
    assert data["provider_message_id"] == "wamid.TEST1"
    assert data["provider_media_id"] == "media_123"
    assert data["recipient_phone"] == PHONE

    # Upload happened before message; payload targets Meta digits format.
    assert [c[0] for c in calls] == ["upload", "message"]
    assert calls[0][2].startswith(b"%PDF-")
    payload = calls[1][1]
    assert payload["to"] == PHONE_DIGITS
    assert payload["type"] == "document"
    assert payload["document"]["id"] == "media_123"
    assert "Sharing your report." in payload["document"]["caption"]
    assert "PolicyLens AI" in payload["document"]["caption"]

    # Token reuse refused (duplicate-send prevention).
    again = await client.post("/api/v1/whatsapp/send", headers=headers,
                              json={"confirmation_token": token})
    assert again.status_code == 409 and again.json()["code"] == "confirmation_already_used"
    assert len(calls) == 2

    listing = await client.get(f"/api/v1/whatsapp/deliveries?report_id={report_id}",
                               headers=headers)
    assert listing.status_code == 200
    assert any(d["id"] == data["id"] and d["status"] == "accepted_by_provider"
               for d in listing.json())


@pytest.mark.asyncio
async def test_template_mode_payload(client, monkeypatch):
    """WHATSAPP_USE_TEMPLATE=true → approved-template document header."""
    user, _doc, report_id = await _ready_report(client)
    calls: list = []
    _mock_meta(monkeypatch, calls=calls)
    monkeypatch.setattr(get_settings(), "whatsapp_use_template", True)
    preview = await _preview_confirm(user["user_id"], report_id)

    async with async_session() as db:
        delivery = await whatsapp_service.send_whatsapp(
            db, user_id=user["user_id"],
            confirmation_token=preview["confirmation_token"],
        )
    assert delivery.status == "accepted_by_provider"
    assert delivery.template_name == "policylens_policy_report"
    payload = calls[1][1]
    assert payload["type"] == "template"
    tpl = payload["template"]
    assert tpl["name"] == "policylens_policy_report"
    assert tpl["language"]["code"] == "en_US"
    header = tpl["components"][0]
    assert header["type"] == "header"
    assert header["parameters"][0]["document"]["id"] == "media_123"


# ---------------------------------------------------------------------------
# Unconfigured provider (honest failure)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_unconfigured_provider_records_failure(client, monkeypatch):
    user, _doc, report_id = await _ready_report(client)
    monkeypatch.setattr(get_settings(), "whatsapp_access_token", "")
    monkeypatch.setattr(get_settings(), "whatsapp_phone_number_id", "")
    preview = await _preview_confirm(user["user_id"], report_id)

    async with async_session() as db:
        with pytest.raises(ApiError) as excinfo:
            await whatsapp_service.send_whatsapp(
                db, user_id=user["user_id"],
                confirmation_token=preview["confirmation_token"],
            )
    assert excinfo.value.code == "provider_not_configured"
    assert excinfo.value.status_code == 503

    async with async_session() as db:
        delivery = await db.get(WhatsAppDelivery, preview["delivery_id"])
    assert delivery.status == "failed"
    assert delivery.failure_reason == "provider_not_configured"
    assert delivery.provider_message_id is None


# ---------------------------------------------------------------------------
# Provider failures: auth (9), upload (10), submission (11), timeout
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_media_upload_failures_are_distinct(client, monkeypatch):
    user, _doc, report_id = await _ready_report(client)
    uid = user["user_id"]

    # Upload auth failure → provider_auth_failed at media_upload stage;
    # the message endpoint must NOT be called.
    calls: list = []
    _mock_meta(monkeypatch, upload_status=401,
               upload_body={"error": {"code": 190, "message": "bad token"}},
               calls=calls)
    preview = await _preview_confirm(uid, report_id)
    async with async_session() as db:
        with pytest.raises(ApiError) as excinfo:
            await whatsapp_service.send_whatsapp(
                db, user_id=uid, confirmation_token=preview["confirmation_token"]
            )
    assert excinfo.value.code == "provider_auth_failed"
    assert [c[0] for c in calls] == ["upload"]
    async with async_session() as db:
        row = await db.get(WhatsAppDelivery, preview["delivery_id"])
    assert row.status == "failed" and row.failure_reason == "provider_auth_failed"
    assert row.failure_detail.startswith("media_upload:")
    assert row.provider_media_id is None

    # Upload 5xx → provider_unavailable, still no message call.
    calls.clear()
    _mock_meta(monkeypatch, upload_status=500, upload_body={}, calls=calls)
    preview = await _preview_confirm(uid, report_id)
    async with async_session() as db:
        with pytest.raises(ApiError) as excinfo:
            await whatsapp_service.send_whatsapp(
                db, user_id=uid, confirmation_token=preview["confirmation_token"]
            )
    assert excinfo.value.code == "provider_unavailable"
    assert [c[0] for c in calls] == ["upload"]


@pytest.mark.asyncio
async def test_message_submission_failures(client, monkeypatch):
    user, _doc, report_id = await _ready_report(client)
    uid = user["user_id"]
    calls: list = []

    # Meta rejection (e.g. recipient not allowed / outside window).
    _mock_meta(monkeypatch, msg_status=400,
               msg_body={"error": {"code": 131030, "message": "recipient not allowed"}},
               calls=calls)
    preview = await _preview_confirm(uid, report_id)
    async with async_session() as db:
        with pytest.raises(ApiError) as excinfo:
            await whatsapp_service.send_whatsapp(
                db, user_id=uid, confirmation_token=preview["confirmation_token"]
            )
    assert excinfo.value.code == "provider_rejected"
    async with async_session() as db:
        row = await db.get(WhatsAppDelivery, preview["delivery_id"])
    assert row.status == "failed" and row.failure_reason == "provider_rejected"
    assert row.failure_detail.startswith("message_submission:")
    assert row.provider_media_id == "media_123"  # upload succeeded, recorded

    # Timeout on submission → provider_timeout (retryable class).
    _mock_meta(monkeypatch, msg_exc=httpx.ReadTimeout("swap"))
    preview = await _preview_confirm(uid, report_id)
    async with async_session() as db:
        with pytest.raises(ApiError) as excinfo:
            await whatsapp_service.send_whatsapp(
                db, user_id=uid, confirmation_token=preview["confirmation_token"]
            )
    assert excinfo.value.code == "provider_timeout"
    assert excinfo.value.status_code == 503


# ---------------------------------------------------------------------------
# Validation: invalid recipient (2), missing report (4), not ready,
# oversized (14), invalid file (15), expiry (7)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_preview_validation_errors(client, monkeypatch):
    user, document_id, report_id = await _ready_report(client)
    uid, headers = user["user_id"], user["headers"]

    for bad in ["12345", "9876543210", "not-a-phone", "+012345678"]:
        resp = await client.post(
            "/api/v1/whatsapp/preview", headers=headers,
            json={"report_id": report_id, "recipient_phone": bad},
        )
        assert resp.status_code == 422, (bad, resp.text)

    missing = await client.post(
        "/api/v1/whatsapp/preview", headers=headers,
        json={"report_id": str(uuid.uuid4()), "recipient_phone": PHONE},
    )
    assert missing.status_code == 404

    async with async_session() as db:
        pending = Report(
            document_id=document_id, analysis_id=None, owner_id=uid, status="pending",
            language="en", report_type="full", version=99, storage_key=None,
        )
        db.add(pending)
        await db.commit()
        pending_id = pending.id
    not_ready = await client.post(
        "/api/v1/whatsapp/preview", headers=headers,
        json={"report_id": pending_id, "recipient_phone": PHONE},
    )
    assert not_ready.status_code == 409
    assert not_ready.json()["code"] == "report_not_ready"

    # Oversized media → 422 attachment_too_large at preview.
    monkeypatch.setattr(get_settings(), "whatsapp_max_media_mb", 0)
    too_big = await client.post(
        "/api/v1/whatsapp/preview", headers=headers,
        json={"report_id": report_id, "recipient_phone": PHONE},
    )
    assert too_big.status_code == 422
    assert too_big.json()["code"] == "attachment_too_large"
    monkeypatch.setattr(get_settings(), "whatsapp_max_media_mb", 100)

    # Corrupt the stored bytes → invalid_report_file at preview.
    async with async_session() as db:
        report = await db.get(Report, report_id)
        path = whatsapp_service.storage_service.resolve_stored_path(report.storage_key)
        original = path.read_bytes()
        path.write_bytes(b"NOT-A-PDF")
    try:
        corrupt = await client.post(
            "/api/v1/whatsapp/preview", headers=headers,
            json={"report_id": report_id, "recipient_phone": PHONE},
        )
        assert corrupt.status_code == 409
        assert corrupt.json()["code"] == "invalid_report_file"
    finally:
        path.write_bytes(original)


@pytest.mark.asyncio
async def test_confirmation_expiry(client):
    user, _doc, report_id = await _ready_report(client)
    async with async_session() as db:
        preview = await whatsapp_service.preview_whatsapp(
            db, user_id=user["user_id"], report_id=report_id, recipient_phone=PHONE
        )
        token_hash = whatsapp_service.hash_confirmation_token(preview["confirmation_token"])
        await db.execute(
            update(whatsapp_service.WhatsAppConfirmation)
            .where(whatsapp_service.WhatsAppConfirmation.token_hash == token_hash)
            .values(expires_at=utcnow() - timedelta(minutes=1))
        )
        await db.commit()
        with pytest.raises(ApiError) as excinfo:
            await whatsapp_service.confirm_whatsapp(
                db, user_id=user["user_id"],
                confirmation_token=preview["confirmation_token"],
            )
    assert excinfo.value.code == "confirmation_expired"


# ---------------------------------------------------------------------------
# Duplicate prevention (13): idempotency-key replay
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_idempotency_key_prevents_duplicate(client, monkeypatch):
    user, _doc, report_id = await _ready_report(client)
    calls: list = []
    _mock_meta(monkeypatch, calls=calls)
    headers = {**user["headers"], "Idempotency-Key": "wa-send-1"}

    first = await _preview_confirm(user["user_id"], report_id)
    r1 = await client.post("/api/v1/whatsapp/send", headers=headers,
                           json={"confirmation_token": first["confirmation_token"]})
    assert r1.status_code == 200, r1.text

    second = await _preview_confirm(user["user_id"], report_id)
    r2 = await client.post("/api/v1/whatsapp/send", headers=headers,
                           json={"confirmation_token": second["confirmation_token"]})
    assert r2.status_code == 200
    assert r2.json()["id"] == r1.json()["id"], "replay must return the original delivery"
    assert [c[0] for c in calls] == ["upload", "message"], "provider called exactly once per stage"


# ---------------------------------------------------------------------------
# Webhooks: verification handshake, signature, lifecycle, duplicates
# ---------------------------------------------------------------------------


def _sign(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def _meta_payload(wamid: str, status: str, ts: int) -> bytes:
    return json.dumps({
        "object": "whatsapp_business_account",
        "entry": [{
            "id": "WABA1",
            "changes": [{
                "field": "messages",
                "value": {
                    "messaging_product": "whatsapp",
                    "metadata": {"phone_number_id": "1234567890"},
                    "statuses": [{
                        "id": wamid, "status": status,
                        "timestamp": str(ts), "recipient_id": PHONE_DIGITS,
                    }],
                },
            }],
        }],
    }).encode()


@pytest.mark.asyncio
async def test_webhook_lifecycle(client, monkeypatch):
    user, _doc, report_id = await _ready_report(client)
    uid = user["user_id"]
    settings = get_settings()
    monkeypatch.setattr(settings, "whatsapp_app_secret", "test-app-secret")
    monkeypatch.setattr(settings, "whatsapp_webhook_verify_token", "verify-me-123")
    _mock_meta(monkeypatch)

    # GET handshake: correct token echoes challenge; wrong token 403.
    ok = await client.get(
        "/api/v1/whatsapp/webhook",
        params={"hub.mode": "subscribe", "hub.verify_token": "verify-me-123",
                "hub.challenge": "challenge-42"},
    )
    assert ok.status_code == 200 and ok.text == "challenge-42"
    bad = await client.get(
        "/api/v1/whatsapp/webhook",
        params={"hub.mode": "subscribe", "hub.verify_token": "wrong",
                "hub.challenge": "challenge-42"},
    )
    assert bad.status_code == 403

    async def accepted_delivery(wamid):
        preview = await _preview_confirm(uid, report_id)
        async with async_session() as db:
            delivery = await whatsapp_service.send_whatsapp(
                db, user_id=uid, confirmation_token=preview["confirmation_token"]
            )
            delivery.provider_message_id = wamid
            await db.commit()
            return delivery.id

    async def fire(wamid, status, ts, *, valid=True):
        body = _meta_payload(wamid, status, ts)
        sig = _sign("test-app-secret", body) if valid else "sha256=deadbeef"
        return await client.post(
            "/api/v1/whatsapp/webhook", content=body,
            headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"},
        )

    base_ts = int(time.time()) - 120
    d1 = await accepted_delivery("wamid.DELIVERED")
    resp = await fire("wamid.DELIVERED", "sent", base_ts)
    assert resp.status_code == 200, resp.text
    async with async_session() as db:
        row = await db.get(WhatsAppDelivery, d1)
    assert row.status == "sent"

    resp = await fire("wamid.DELIVERED", "delivered", base_ts + 10)
    assert resp.status_code == 200
    async with async_session() as db:
        row = await db.get(WhatsAppDelivery, d1)
    assert row.status == "delivered" and row.delivered_at is not None

    # Duplicate event → deduped.
    dup = await fire("wamid.DELIVERED", "delivered", base_ts + 10)
    assert dup.status_code == 200
    assert dup.json()["results"][0]["duplicate"] is True

    # Out-of-order older status must not regress `delivered`.
    resp = await fire("wamid.DELIVERED", "sent", base_ts + 20)
    assert resp.status_code == 200
    async with async_session() as db:
        row = await db.get(WhatsAppDelivery, d1)
    assert row.status == "delivered"

    resp = await fire("wamid.DELIVERED", "read", base_ts + 30)
    assert resp.status_code == 200
    async with async_session() as db:
        row = await db.get(WhatsAppDelivery, d1)
    assert row.status == "read" and row.read_at is not None

    # Forged signature → 401, no state change.
    forged = await fire("wamid.DELIVERED", "failed", base_ts + 40, valid=False)
    assert forged.status_code == 401
    async with async_session() as db:
        row = await db.get(WhatsAppDelivery, d1)
    assert row.status == "read"

    # Failed event on a fresh delivery.
    d2 = await accepted_delivery("wamid.FAILED")
    resp = await fire("wamid.FAILED", "failed", base_ts + 50)
    assert resp.status_code == 200
    async with async_session() as db:
        row = await db.get(WhatsAppDelivery, d2)
    assert row.status == "failed" and row.failure_reason == "provider_failed_event"


# ---------------------------------------------------------------------------
# MCP gating (missing confirmation 6, manipulation, unauthorized  invocation)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_mcp_whatsapp_tool_gating(client, monkeypatch):
    user, _doc, report_id = await _ready_report(client)
    uid = user["user_id"]
    _mock_meta(monkeypatch)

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
            "send_policy_report_whatsapp",
            {"report_id": report_id, "recipient_phone": PHONE},
        ))
        assert no_token["success"] is False
        assert no_token["error_code"] == "confirmation_required"

        # (Invalid-phone validation is asserted at core level below;
        # FastMCP's own arg schema also rejects too-short numbers.)

        preview = await _preview_confirm(uid, report_id)
        token = preview["confirmation_token"]

        manipulated = env_of(await session_client.call_tool(
            "send_policy_report_whatsapp",
            {"report_id": report_id, "recipient_phone": "+14155552671",
             "confirmation_token": token},
        ))
        assert manipulated["success"] is False
        assert manipulated["error_code"] == "invalid_argument"

        sent = env_of(await session_client.call_tool(
            "send_policy_report_whatsapp",
            {"report_id": report_id, "recipient_phone": PHONE,
             "confirmation_token": token},
        ))
        assert sent["success"] is True, sent
        assert sent["data"]["status"] == "accepted_by_provider"
        assert sent["data"]["provider_message_id"] == "wamid.TEST1"

        # confirmation_id alias works for a fresh preview.
        preview2 = await _preview_confirm(uid, report_id)
        sent2 = env_of(await session_client.call_tool(
            "send_policy_report_whatsapp",
            {"report_id": report_id, "recipient_phone": PHONE,
             "confirmation_id": preview2["confirmation_token"]},
        ))
        assert sent2["success"] is True, sent2
    finally:
        await ctx.__aexit__(None, None, None)
        mcp_auth.reset_auth_context(token_ctx)


@pytest.mark.asyncio
async def test_langgraph_adapter_prepares_but_cannot_send(client):
    """§10: adapter can prepare a preview; no send/confirm tool exists."""
    from mcp_server.langgraph_adapter import build_user_mcp_tools

    user, _doc, report_id = await _ready_report(client)
    uid = user["user_id"]
    tools = build_user_mcp_tools(uid)
    names = {t.name for t in tools}
    assert "prepare_whatsapp_preview" in names
    assert "send_policy_report_whatsapp" not in names

    prep = next(t for t in tools if t.name == "prepare_whatsapp_preview")
    env = await prep.coroutine(report_id=report_id, recipient_phone=PHONE)
    assert env["success"] is True
    assert env["data"]["preview"]["recipient_phone"] == PHONE
    assert "confirm" in env["data"]["next_step"].lower()

    async with async_session() as db:
        delivery = await db.get(WhatsAppDelivery, env["data"]["delivery_id"])
    assert delivery.status == "pending_confirmation"

    # Core-level invalid phone → invalid_argument envelope.
    bad_phone = await delivery_tools.send_policy_report_whatsapp(
        user_id=uid, report_id=report_id, recipient_phone="12345",
        confirmation_token="whatever-token-value",
    )
    assert bad_phone["success"] is False
    assert bad_phone["error_code"] == "invalid_argument"

    # Agent-prepared preview is unconfirmed: MCP send still refused.
    async with async_session() as db:
        raw = await whatsapp_service.preview_whatsapp(
            db, user_id=uid, report_id=report_id, recipient_phone=PHONE
        )
    env2 = await delivery_tools.send_policy_report_whatsapp(
        user_id=uid, report_id=report_id, recipient_phone=PHONE,
        confirmation_token=raw["confirmation_token"],
    )
    assert env2["success"] is False
    assert env2["error_code"] == "confirmation_required"


# ---------------------------------------------------------------------------
# Cross-user security (5 + §12): preview/confirm/list/get/token misuse
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_cross_user_whatsapp_security(client):
    user, _doc, report_id = await _ready_report(client)
    other = await register_user(client)
    preview = await _preview_confirm(user["user_id"], report_id)
    token = preview["confirmation_token"]
    delivery_id = preview["delivery_id"]

    denied_preview = await client.post(
        "/api/v1/whatsapp/preview", headers=other["headers"],
        json={"report_id": report_id, "recipient_phone": PHONE},
    )
    assert denied_preview.status_code == 404

    denied_confirm = await client.post(
        "/api/v1/whatsapp/confirm", headers=other["headers"],
        json={"confirmation_token": token},
    )
    assert denied_confirm.status_code == 404

    denied_get = await client.get(f"/api/v1/whatsapp/deliveries/{delivery_id}",
                                  headers=other["headers"])
    assert denied_get.status_code == 404

    other_list = await client.get("/api/v1/whatsapp/deliveries",
                                  headers=other["headers"])
    assert other_list.json() == []

    # Recipient manipulation via REST (different number than confirmed).
    manipulated = await client.post(
        "/api/v1/whatsapp/send", headers=user["headers"],
        json={"confirmation_token": token, "recipient_phone": "+14155552671"},
    )
    assert manipulated.status_code == 422

    # Token misuse via MCP core as the other user → not found, no leak
    # of the owner's recipient number in the envelope.
    env = await delivery_tools.send_policy_report_whatsapp(
        user_id=other["user_id"], report_id=report_id,
        recipient_phone=PHONE, confirmation_token=token,
    )
    assert env["success"] is False
    assert env["error_code"] == "resource_not_found"
    assert PHONE_DIGITS not in json.dumps(env)
