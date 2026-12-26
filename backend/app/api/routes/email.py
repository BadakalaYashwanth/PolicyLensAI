"""Email delivery endpoints (Step 12 §8).

  POST /email/preview            create pending delivery + confirmation token
  POST /email/confirm            explicit user confirmation (JWT required)
  POST /email/send               consume confirmed token → provider submit
  GET  /email/deliveries         owner-scoped history (?report_id=)
  GET  /email/deliveries/{id}    one delivery
  POST /email/webhooks/resend    Svix-signed provider events (no JWT)

Send is rate-limited per user; an optional `Idempotency-Key` header
makes retries safe (replay returns the original delivery).
"""

import json
import logging
import time
from collections import defaultdict

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.exceptions import ApiError
from app.database.session import async_session, get_db
from app.database.models.user import User
from app.schemas.email import (
    EmailConfirmRequest,
    EmailDeliveryPublic,
    EmailPreviewRequest,
    EmailPreviewResponse,
    EmailSendRequest,
)
from app.services import email_service

logger = logging.getLogger("policylens.email.api")

router = APIRouter(prefix="/email", tags=["email"])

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


def _public(delivery) -> EmailDeliveryPublic:
    return EmailDeliveryPublic(**email_service.delivery_public(delivery))


@router.post("/preview", response_model=EmailPreviewResponse, status_code=201)
async def preview_email(
    payload: EmailPreviewRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await email_service.preview_email(
        db,
        user_id=current_user.id,
        report_id=payload.report_id,
        recipient_email=payload.recipient_email,
        subject=payload.subject,
        message=payload.message,
        retry_of_delivery_id=payload.retry_of_delivery_id,
        language=payload.language,
    )
    return EmailPreviewResponse(**result)


@router.post("/confirm", response_model=EmailDeliveryPublic)
async def confirm_email(
    payload: EmailConfirmRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    delivery = await email_service.confirm_email(
        db, user_id=current_user.id, confirmation_token=payload.confirmation_token
    )
    return _public(delivery)


@router.post("/send", response_model=EmailDeliveryPublic)
async def send_email(
    payload: EmailSendRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if _send_rate_limited(current_user.id):
        raise ApiError(
            429, "rate_limited",
            "Too many email send attempts. Please wait a moment and retry.",
        )
    delivery = await email_service.send_email(
        db,
        user_id=current_user.id,
        confirmation_token=payload.confirmation_token,
        recipient_email=payload.recipient_email,
        subject=payload.subject,
        idempotency_key=idempotency_key,
    )
    return _public(delivery)


@router.get("/deliveries", response_model=list[EmailDeliveryPublic])
async def list_deliveries(
    report_id: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    deliveries = await email_service.list_deliveries(
        db, user_id=current_user.id, report_id=report_id
    )
    return [_public(d) for d in deliveries]


@router.get("/deliveries/{delivery_id}", response_model=EmailDeliveryPublic)
async def get_delivery(
    delivery_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    delivery = await email_service.get_owned_delivery(
        db, user_id=current_user.id, delivery_id=delivery_id
    )
    return _public(delivery)


@router.post("/webhooks/{provider}")
async def receive_webhook(provider: str, request: Request):
    """Provider webhook receiver. Signature-verified; idempotent."""
    settings = get_settings()
    if provider != "resend":
        return JSONResponse(status_code=404, content={"detail": "Unknown provider."})
    if not settings.resend_webhook_secret:
        return JSONResponse(
            status_code=503,
            content={"detail": "Webhook receiver is not configured."},
        )
    body = await request.body()
    if not email_service.verify_webhook_signature(
        secret=settings.resend_webhook_secret,
        svix_id=request.headers.get("svix-id", ""),
        svix_timestamp=request.headers.get("svix-timestamp", ""),
        svix_signature=request.headers.get("svix-signature", ""),
        body=body,
    ):
        logger.warning("email_webhook_invalid_signature provider=%s", provider)
        return JSONResponse(
            status_code=401, content={"detail": "Invalid webhook signature."}
        )
    try:
        payload = json.loads(body.decode() or "{}")
    except (ValueError, UnicodeDecodeError):
        return JSONResponse(status_code=400, content={"detail": "Malformed payload."})

    event_type = str(payload.get("type") or "")
    data = payload.get("data") or {}
    event_id = request.headers.get("svix-id") or str(data.get("email_id") or "")
    provider_message_id = data.get("email_id")

    async with async_session() as db:  # shared session factory
        result = await email_service.process_provider_event(
            db,
            provider=provider,
            provider_event_id=event_id,
            event_type=event_type,
            provider_message_id=provider_message_id,
        )
    return {"ok": True, **result}
