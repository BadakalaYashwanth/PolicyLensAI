"""WhatsApp delivery endpoints (Step 13 §9).

  POST /whatsapp/preview     create pending delivery + confirmation token
  POST /whatsapp/confirm     explicit user confirmation (JWT required)
  POST /whatsapp/send        consume confirmed token → media upload → message
  GET  /whatsapp/deliveries  owner-scoped history (?report_id=)
  GET  /whatsapp/deliveries/{id}
  GET  /whatsapp/webhook     Meta verification handshake (hub.* params)
  POST /whatsapp/webhook     signed status events (no JWT, HMAC-verified)

Send is rate-limited per user; an optional `Idempotency-Key` header
makes retries safe (replay returns the original delivery).
"""

import json
import logging
import time
from collections import defaultdict

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.exceptions import ApiError
from app.database.session import async_session, get_db
from app.database.models.user import User
from app.schemas.whatsapp import (
    WhatsAppConfirmRequest,
    WhatsAppDeliveryPublic,
    WhatsAppPreviewRequest,
    WhatsAppPreviewResponse,
    WhatsAppSendRequest,
)
from app.services import whatsapp_service

logger = logging.getLogger("policylens.whatsapp.api")

router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])

_SEND_LIMIT_PER_MINUTE = 10
_send_hits: dict[str, list[float]] = defaultdict(list)


def _send_rate_limited(user_id: str) -> bool:
    now = time.monotonic()
    window = [t for t in _send_hits[user_id] if now - t < 60.0]
    if len(window) >= _SEND_LIMIT_PER_MINUTE:
        _send_hits[user_id] = window
        return True
    window.append(now)
    _send_hits[user_id] = window
    return False


def _public(delivery) -> WhatsAppDeliveryPublic:
    return WhatsAppDeliveryPublic(**whatsapp_service.delivery_public(delivery))


@router.post("/preview", response_model=WhatsAppPreviewResponse, status_code=201)
async def preview_whatsapp(
    payload: WhatsAppPreviewRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await whatsapp_service.preview_whatsapp(
        db,
        user_id=current_user.id,
        report_id=payload.report_id,
        recipient_phone=payload.recipient_phone,
        message=payload.message,
        retry_of_delivery_id=payload.retry_of_delivery_id,
        language=payload.language,
    )
    return WhatsAppPreviewResponse(**result)


@router.post("/confirm", response_model=WhatsAppDeliveryPublic)
async def confirm_whatsapp(
    payload: WhatsAppConfirmRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    delivery = await whatsapp_service.confirm_whatsapp(
        db, user_id=current_user.id, confirmation_token=payload.confirmation_token
    )
    return _public(delivery)


@router.post("/send", response_model=WhatsAppDeliveryPublic)
async def send_whatsapp(
    payload: WhatsAppSendRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if _send_rate_limited(current_user.id):
        raise ApiError(
            429, "rate_limited",
            "Too many WhatsApp send attempts. Please wait a moment and retry.",
        )
    delivery = await whatsapp_service.send_whatsapp(
        db,
        user_id=current_user.id,
        confirmation_token=payload.confirmation_token,
        recipient_phone=payload.recipient_phone,
        message=payload.message,
        idempotency_key=idempotency_key,
    )
    return _public(delivery)


@router.get("/deliveries", response_model=list[WhatsAppDeliveryPublic])
async def list_deliveries(
    report_id: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    deliveries = await whatsapp_service.list_deliveries(
        db, user_id=current_user.id, report_id=report_id
    )
    return [_public(d) for d in deliveries]


@router.get("/deliveries/{delivery_id}", response_model=WhatsAppDeliveryPublic)
async def get_delivery(
    delivery_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    delivery = await whatsapp_service.get_owned_delivery(
        db, user_id=current_user.id, delivery_id=delivery_id
    )
    return _public(delivery)


@router.get("/webhook")
async def verify_webhook(request: Request):
    """Meta subscription handshake: echo hub.challenge when token matches."""
    settings = get_settings()
    if not settings.whatsapp_webhook_verify_token:
        return JSONResponse(
            status_code=503, content={"detail": "Webhook verification is not configured."}
        )
    params = request.query_params
    if params.get("hub.mode") == "subscribe" and whatsapp_service.verify_webhook_token(
        params.get("hub.verify_token")
    ):
        challenge = params.get("hub.challenge") or ""
        return PlainTextResponse(content=challenge, status_code=200)
    logger.warning("whatsapp_webhook_verification_failed")
    return JSONResponse(status_code=403, content={"detail": "Verification failed."})


def _extract_statuses(payload: dict) -> list[dict]:
    """Pull status entries out of a Meta webhook payload (defensively)."""
    out: list[dict] = []
    if not isinstance(payload, dict):
        return out
    for entry in payload.get("entry") or []:
        if not isinstance(entry, dict):
            continue
        for change in entry.get("changes") or []:
            if not isinstance(change, dict):
                continue
            value = change.get("value") or {}
            if not isinstance(value, dict):
                continue
            for status in value.get("statuses") or []:
                if isinstance(status, dict) and status.get("id") and status.get("status"):
                    out.append(status)
    return out


@router.post("/webhook")
async def receive_webhook(request: Request):
    """Provider webhook receiver. HMAC-verified; idempotent per event."""
    settings = get_settings()
    if not settings.whatsapp_app_secret:
        return JSONResponse(
            status_code=503,
            content={"detail": "Webhook receiver is not configured."},
        )
    body = await request.body()
    if not whatsapp_service.verify_webhook_signature(
        secret=settings.whatsapp_app_secret,
        signature_header=request.headers.get("x-hub-signature-256", ""),
        body=body,
    ):
        logger.warning("whatsapp_webhook_invalid_signature")
        return JSONResponse(
            status_code=401, content={"detail": "Invalid webhook signature."}
        )
    try:
        payload = json.loads(body.decode() or "{}")
    except (ValueError, UnicodeDecodeError):
        return JSONResponse(status_code=400, content={"detail": "Malformed payload."})

    results = []
    async with async_session() as db:
        for status in _extract_statuses(payload):
            wamid = str(status.get("id"))
            event_type = str(status.get("status"))
            timestamp = status.get("timestamp")
            # Meta status webhooks carry no unique event id; the
            # (wamid, status, timestamp) composite is the dedupe key.
            event_id = f"{wamid}:{event_type}:{timestamp}"
            results.append(
                await whatsapp_service.process_provider_event(
                    db,
                    provider="meta",
                    provider_event_id=event_id,
                    event_type=event_type,
                    provider_message_id=wamid,
                    timestamp=timestamp,
                )
            )
    return {"ok": True, "processed": len(results), "results": results}
