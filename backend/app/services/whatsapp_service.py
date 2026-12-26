"""WhatsApp delivery service (Step 13).

Real provider integration (Meta WhatsApp Business Platform Cloud API)
behind the same confirmation workflow as Step 12 email: nothing is
sent until an authenticated user has previewed and explicitly
confirmed the exact report+recipient+message, via a single-use
expiring token. The stored Step 10 PDF is uploaded as media, then
sent as a document message (or as an approved-template document
header when `WHATSAPP_USE_TEMPLATE=true`). Provider acceptance is
recorded as `accepted_by_provider`; `sent`/`delivered`/`read` are set
only from verified provider webhook events.

Without provider configuration (access token / phone-number ID unset)
sends fail honestly as `provider_not_configured` — delivery is never
simulated and success is never claimed without a provider response.
No unofficial WhatsApp automation is used anywhere.
"""

import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ApiError, conflict, not_found, validation_failed
from app.database.models.report import Report
from app.database.models.whatsapp_delivery import (
    WhatsAppConfirmation,
    WhatsAppDelivery,
    WhatsAppDeliveryEvent,
)
from app.services import email_service, storage_service

logger = logging.getLogger("policylens.whatsapp")

MAX_USER_MESSAGE_CHARS = 600
_CAPTION_LIMIT = 1024

FAILURE_MESSAGES = {
    "provider_not_configured": "WhatsApp delivery is not configured on the server yet. Nothing was sent.",
    "provider_auth_failed": "The WhatsApp provider rejected the server credentials. Nothing was delivered.",
    "provider_timeout": "The WhatsApp provider did not respond in time. Please retry.",
    "provider_unavailable": "The WhatsApp provider is temporarily unavailable. Please retry.",
    "provider_rate_limited": "The WhatsApp provider rate-limited the request. Please retry shortly.",
    "provider_rejected": "The WhatsApp provider rejected this message (invalid recipient, unapproved template, or outside the messaging window). Nothing was delivered.",
    "attachment_too_large": "The report exceeds the WhatsApp media size limit.",
    "invalid_report_file": "The generated report file is missing or corrupted and cannot be sent.",
    "provider_failed_event": "The provider reported a delivery failure for this message.",
}


class ProviderSubmissionError(Exception):
    def __init__(self, code: str, *, detail: str | None = None, stage: str = "message_submission"):
        super().__init__(FAILURE_MESSAGES.get(code, code))
        self.code = code
        self.detail = detail
        self.stage = stage


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _is_expired(confirmation: WhatsAppConfirmation) -> bool:
    expires = _aware(confirmation.expires_at)
    return expires is not None and _now() > expires


def hash_confirmation_token(token: str) -> str:
    return email_service.hash_confirmation_token(token)


# ---------------------------------------------------------------------------
# Phone numbers: international format, country code required.
# Stored/returned to Meta as digits only (no leading '+', no separators).
# ---------------------------------------------------------------------------

_PHONE_ALLOWED = set("0123456789+()-. \t")


def normalize_phone(raw: str) -> str:
    """Normalize an international number to Meta digits format.

    Accepts `+919876543210`, `0091 98765 43210`, `(91) ...` style
    separators, or bare international digits (`919876543210`).
    Rejects anything without a plausible country code (short/local
    numbers, leading zero, >15 digits). No country is assumed.
    """
    text = (raw or "").strip()
    if not text:
        raise validation_failed("Recipient phone number is required.")
    if any(ch not in _PHONE_ALLOWED for ch in text):
        raise validation_failed(
            "Recipient phone number must be an international number, "
            "e.g. +919876543210 (include the country code)."
        )
    cleaned = "".join(ch for ch in text if ch not in " \t-().")
    if cleaned.startswith("+"):
        digits = cleaned[1:]
    elif cleaned.startswith("00"):
        digits = cleaned[2:]
    else:
        digits = cleaned
        # Bare digits must plausibly embed a country code (short local
        # numbers without '+'/'00' are rejected as incomplete).
        if len(digits) < 11:
            raise validation_failed(
                "Recipient phone number must be a complete international number "
                "including country code, e.g. +919876543210."
            )
    if not digits.isdigit() or not (8 <= len(digits) <= 15) or digits.startswith("0"):
        raise validation_failed(
            "Recipient phone number must be a complete international number "
            "including country code, e.g. +919876543210."
        )
    return digits


def display_phone(normalized_digits: str) -> str:
    return f"+{normalized_digits}"


def mask_phone(normalized_digits: str) -> str:
    """Masked form safe for logs (never log full numbers)."""
    if len(normalized_digits) <= 4:
        return "***"
    return f"+{normalized_digits[:2]}***{normalized_digits[-2:]}"


def _template_language_note(language: str) -> str:
    """Step 14 honesty note: Meta templates must pre-exist in the target
    language in the business account; we never claim otherwise (\u00a79)."""
    from app.services.translation_service import DELIVERY_STRINGS, language_name

    return DELIVERY_STRINGS["template_english_note"][language].format(
        language_name=language_name(language)
    )


def report_label(report: Report) -> str:
    kind = "Executive summary" if (report.report_type or "full") == "executive" else "Full report"
    return f"{kind} v{report.version or 1}"


def load_report_bytes(report: Report) -> bytes:
    """Read the exact stored PDF (never regenerated) with integrity checks."""
    settings = get_settings()
    if not report.storage_key:
        raise conflict("report_not_ready", "This report is not ready for delivery yet.")
    path = storage_service.resolve_stored_path(report.storage_key)
    if path is None or not path.exists():
        raise conflict("invalid_report_file", FAILURE_MESSAGES["invalid_report_file"])
    data = path.read_bytes()
    if len(data) > settings.whatsapp_max_media_mb * 1024 * 1024:
        raise ApiError(422, "attachment_too_large", FAILURE_MESSAGES["attachment_too_large"])
    if not data.startswith(b"%PDF-"):
        raise conflict("invalid_report_file", FAILURE_MESSAGES["invalid_report_file"])
    return data


# ---------------------------------------------------------------------------
# Message content (generic, spec-approved copy — no invented findings)
# ---------------------------------------------------------------------------


def build_caption(
    *, report: Report, user_message: str | None, language: str = "en"
) -> str:
    if language and language != "en":
        # Step 14: localized caption (document-message path). The template
        # path never uses captions — see the preview note there.
        from app.services.translation_service import DELIVERY_STRINGS, localized_delivery

        kind = report.report_type or "full"
        caption = localized_delivery(language, kind)["whatsapp_message"]
        note = (user_message or "").strip()
        if note:
            caption += f"\n\n{DELIVERY_STRINGS['from_sender'][language]}\n{note}"
        return caption[:_CAPTION_LIMIT]
    lines = [
        "Hello,",
        "",
        "Your PolicyLens AI insurance analysis report is ready.",
        "",
        f"Report: {report_label(report)}",
        "",
        "Please find your report attached.",
        "",
        "The report includes:",
        "Policy overview, Pros and Cons, important exclusions, waiting",
        "periods, policy restrictions, and Questions to Ask.",
    ]
    note = (user_message or "").strip()
    if note:
        lines += ["", "Message from the sender:", note]
    lines += ["", "Regards,", "PolicyLens AI"]
    caption = "\n".join(lines)
    return caption[:_CAPTION_LIMIT]


# ---------------------------------------------------------------------------
# Provider submission (Meta Cloud API via httpx; transports injectable)
# ---------------------------------------------------------------------------


def _graph_base() -> str:
    return f"https://graph.facebook.com/{get_settings().whatsapp_api_version}"


def provider_configured() -> bool:
    settings = get_settings()
    return (
        settings.whatsapp_provider == "meta"
        and bool(settings.whatsapp_access_token)
        and bool(settings.whatsapp_phone_number_id)
    )


async def _upload_media_to_provider(*, pdf_bytes: bytes, filename: str) -> tuple[int, dict]:
    settings = get_settings()
    async with httpx.AsyncClient(timeout=settings.whatsapp_send_timeout_seconds) as client:
        resp = await client.post(
            f"{_graph_base()}/{settings.whatsapp_phone_number_id}/media",
            headers={"Authorization": f"Bearer {settings.whatsapp_access_token}"},
            files={"file": (filename, pdf_bytes, "application/pdf")},
            data={"messaging_product": "whatsapp", "type": "application/pdf"},
        )
        try:
            body = resp.json()
        except ValueError:
            body = {}
        return resp.status_code, body


async def _post_message_to_provider(payload: dict) -> tuple[int, dict]:
    settings = get_settings()
    async with httpx.AsyncClient(timeout=settings.whatsapp_send_timeout_seconds) as client:
        resp = await client.post(
            f"{_graph_base()}/{settings.whatsapp_phone_number_id}/messages",
            json=payload,
            headers={"Authorization": f"Bearer {settings.whatsapp_access_token}"},
        )
        try:
            body = resp.json()
        except ValueError:
            body = {}
        return resp.status_code, body


def _map_provider_error(status: int, body, *, stage: str) -> ProviderSubmissionError:
    err = {}
    if isinstance(body, dict) and isinstance(body.get("error"), dict):
        err = body["error"]
    meta_code = err.get("code")
    detail = str(err.get("message") or "")[:200] or None
    if status in (401, 403) or meta_code in (190, 102, 103):
        logger.warning("whatsapp_provider_auth_failed stage=%s status=%d meta_code=%s", stage, status, meta_code)
        return ProviderSubmissionError("provider_auth_failed", stage=stage)
    if status == 429 or meta_code == 130429:
        return ProviderSubmissionError("provider_rate_limited", stage=stage)
    if status >= 500:
        logger.warning("whatsapp_provider_error stage=%s status=%d meta_code=%s", stage, status, meta_code)
        return ProviderSubmissionError("provider_unavailable", stage=stage)
    logger.warning("whatsapp_provider_rejected stage=%s status=%d meta_code=%s detail=%s", stage, status, meta_code, detail)
    return ProviderSubmissionError("provider_rejected", detail=detail, stage=stage)


async def upload_media(*, pdf_bytes: bytes, filename: str) -> str:
    """Upload the PDF as media; returns the provider media id."""
    try:
        status, body = await _upload_media_to_provider(pdf_bytes=pdf_bytes, filename=filename)
    except (httpx.TimeoutException, httpx.ConnectTimeout, httpx.ReadTimeout):
        logger.warning("whatsapp_media_upload_timeout")
        raise ProviderSubmissionError("provider_timeout", stage="media_upload")
    except httpx.HTTPError:
        logger.warning("whatsapp_media_upload_transport_error", exc_info=True)
        raise ProviderSubmissionError("provider_unavailable", stage="media_upload")
    if status in (200, 201) and isinstance(body, dict) and body.get("id"):
        return str(body["id"])
    raise _map_provider_error(status, body, stage="media_upload")


async def submit_message(
    *,
    report: Report,
    recipient_digits: str,
    media_id: str,
    filename: str,
    user_message: str | None,
    language: str = "en",
) -> str:
    """Send the document (or approved template); returns the wamid."""
    settings = get_settings()
    if settings.whatsapp_use_template:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient_digits,
            "type": "template",
            "template": {
                "name": settings.whatsapp_template_name,
                "language": {"code": settings.whatsapp_template_language},
                "components": [
                    {
                        "type": "header",
                        "parameters": [
                            {"type": "document", "document": {"id": media_id}}
                        ],
                    },
                    {
                        "type": "body",
                        "parameters": [
                            {"type": "text", "text": report_label(report)}
                        ],
                    },
                ],
            },
        }
    else:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient_digits,
            "type": "document",
            "document": {
                "id": media_id,
                "filename": filename,
                "caption": build_caption(
                    report=report, user_message=user_message, language=language
                ),
            },
        }
    try:
        status, body = await _post_message_to_provider(payload)
    except (httpx.TimeoutException, httpx.ConnectTimeout, httpx.ReadTimeout):
        logger.warning("whatsapp_message_timeout")
        raise ProviderSubmissionError("provider_timeout", stage="message_submission")
    except httpx.HTTPError:
        logger.warning("whatsapp_message_transport_error", exc_info=True)
        raise ProviderSubmissionError("provider_unavailable", stage="message_submission")
    if status in (200, 201) and isinstance(body, dict):
        messages = body.get("messages") or []
        if messages and messages[0].get("id"):
            return str(messages[0]["id"])
    raise _map_provider_error(status, body, stage="message_submission")


# ---------------------------------------------------------------------------
# Confirmation workflow
# ---------------------------------------------------------------------------


async def preview_whatsapp(
    db: AsyncSession,
    *,
    user_id: str,
    report_id: str,
    recipient_phone: str,
    message: str | None = None,
    retry_of_delivery_id: str | None = None,
    language: str | None = None,
) -> dict:
    """Create a pending delivery + single-use confirmation token."""
    settings = get_settings()
    digits = normalize_phone(recipient_phone)
    final_message = (message or "").strip() or None
    if final_message and len(final_message) > MAX_USER_MESSAGE_CHARS:
        raise validation_failed(
            f"Message is too long for a WhatsApp caption (max {MAX_USER_MESSAGE_CHARS} characters)."
        )

    report = await email_service.owned_ready_report(db, user_id=user_id, report_id=report_id)
    pdf_bytes = load_report_bytes(report)  # size/type checks fail fast at preview
    # Step 14: explicit choice wins; otherwise the report's language.
    from app.services.translation_service import validate_language

    effective_language = validate_language(language or getattr(report, "language", None))

    retry_count = 0
    if retry_of_delivery_id:
        parent = await db.get(WhatsAppDelivery, retry_of_delivery_id)
        if parent is None or parent.user_id != user_id:
            raise not_found("Delivery")
        retry_count = int(parent.retry_count or 0) + 1

    use_template = bool(settings.whatsapp_use_template)
    delivery = WhatsAppDelivery(
        user_id=user_id,
        report_id=report.id,
        recipient_phone=digits,
        message=final_message,
        language=effective_language,
        provider=settings.whatsapp_provider,
        template_name=settings.whatsapp_template_name if use_template else None,
        status="pending_confirmation",
        retry_count=retry_count,
        retry_of_id=retry_of_delivery_id,
    )
    db.add(delivery)
    await db.flush()

    token = secrets.token_urlsafe(32)
    confirmation = WhatsAppConfirmation(
        token_hash=hash_confirmation_token(token),
        user_id=user_id,
        delivery_id=delivery.id,
        report_id=report.id,
        recipient_phone=digits,
        message=final_message,
        expires_at=_now() + timedelta(minutes=settings.whatsapp_confirmation_ttl_minutes),
    )
    db.add(confirmation)
    await db.commit()
    await db.refresh(delivery)
    await db.refresh(confirmation)

    logger.info(
        "whatsapp_preview_created user=%s report=%s delivery=%s recipient=%s",
        user_id, report.id, delivery.id, mask_phone(digits),
    )
    return {
        "delivery_id": delivery.id,
        "confirmation_token": token,
        "expires_at": confirmation.expires_at.isoformat(),
        "preview": {
            "report_id": report.id,
            "attachment_filename": email_service.attachment_filename(report),
            "attachment_size_bytes": len(pdf_bytes),
            "recipient_phone": display_phone(digits),
            "message": (
                final_message
                if effective_language == "en"
                else build_caption(
                    report=report, user_message=final_message, language=effective_language
                )
            ),
            "template_name": delivery.template_name,
            "messaging_note": (
                (
                    "Sent with the approved WhatsApp template (document header). "
                    + _template_language_note(effective_language)
                    if effective_language != "en"
                    else "Sent with the approved WhatsApp template (document header)."
                )
                if use_template
                else "Sent as a WhatsApp document message. Outside WhatsApp's "
                "24-hour customer-service window an approved template is required."
            ),
            "language": effective_language,
        },
    }


async def load_confirmation(
    db: AsyncSession, *, user_id: str, confirmation_token: str
) -> WhatsAppConfirmation:
    token = (confirmation_token or "").strip()
    if not token:
        raise ApiError(
            409, "confirmation_required",
            "WhatsApp sending requires an explicit confirmation from the preview step.",
        )
    confirmation = await db.scalar(
        select(WhatsAppConfirmation).where(
            WhatsAppConfirmation.token_hash == hash_confirmation_token(token)
        )
    )
    if confirmation is None or confirmation.user_id != user_id:
        raise not_found("Confirmation")
    return confirmation


async def confirm_whatsapp(
    db: AsyncSession, *, user_id: str, confirmation_token: str
) -> WhatsAppDelivery:
    """Mark a preview confirmation as explicitly confirmed (idempotent)."""
    confirmation = await load_confirmation(
        db, user_id=user_id, confirmation_token=confirmation_token
    )
    if confirmation.consumed_at is not None:
        raise conflict("confirmation_already_used", "This confirmation has already been used to send a WhatsApp message.")
    if _is_expired(confirmation):
        raise conflict("confirmation_expired", "This confirmation has expired. Preview the message again.")
    if confirmation.confirmed_at is None:
        confirmation.confirmed_at = _now()
        await db.commit()
        await db.refresh(confirmation)
    delivery = await db.get(WhatsAppDelivery, confirmation.delivery_id)
    assert delivery is not None
    return delivery


def _fail_delivery(delivery: WhatsAppDelivery, reason: str, detail: str | None) -> None:
    delivery.status = "failed"
    delivery.failure_reason = reason
    delivery.failure_detail = detail


async def send_whatsapp(
    db: AsyncSession,
    *,
    user_id: str,
    confirmation_token: str,
    recipient_phone: str | None = None,
    message: str | None = None,
    idempotency_key: str | None = None,
) -> WhatsAppDelivery:
    """Consume a confirmed token: upload media, then submit the message.

    Recipient/message arguments, when supplied, must match the bound
    confirmation snapshot (recipient-manipulation guard).
    """
    if idempotency_key:
        existing = await db.scalar(
            select(WhatsAppDelivery).where(
                WhatsAppDelivery.user_id == user_id,
                WhatsAppDelivery.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            return existing

    confirmation = await load_confirmation(
        db, user_id=user_id, confirmation_token=confirmation_token
    )
    if recipient_phone:
        if normalize_phone(recipient_phone) != confirmation.recipient_phone:
            raise validation_failed(
                "Recipient does not match the confirmed WhatsApp preview. "
                "Preview again for a different number."
            )
    if message is not None and (message.strip() or None) != confirmation.message:
        raise validation_failed(
            "Message does not match the confirmed WhatsApp preview. "
            "Preview again with the intended message."
        )
    if confirmation.consumed_at is not None:
        raise conflict("confirmation_already_used", "This confirmation has already been used to send a WhatsApp message.")
    if confirmation.confirmed_at is None:
        raise ApiError(
            409, "confirmation_required",
            "The WhatsApp message has not been confirmed yet. Review the preview and confirm first.",
        )
    if _is_expired(confirmation):
        raise conflict("confirmation_expired", "This confirmation has expired. Preview the message again.")

    # Atomic single-use consumption.
    now = _now()
    result = await db.execute(
        update(WhatsAppConfirmation)
        .where(
            WhatsAppConfirmation.id == confirmation.id,
            WhatsAppConfirmation.consumed_at.is_(None),
        )
        .values(consumed_at=now)
    )
    if result.rowcount != 1:
        await db.rollback()
        raise conflict("confirmation_already_used", "This confirmation has already been used to send a WhatsApp message.")
    await db.commit()

    delivery = await db.get(WhatsAppDelivery, confirmation.delivery_id)
    assert delivery is not None
    delivery.idempotency_key = idempotency_key
    delivery.submitted_at = now
    await db.commit()

    try:
        report = await email_service.owned_ready_report(
            db, user_id=user_id, report_id=confirmation.report_id
        )
        pdf_bytes = load_report_bytes(report)
    except ApiError as exc:
        _fail_delivery(delivery, exc.code, exc.message)
        await db.commit()
        raise

    if not provider_configured():
        _fail_delivery(
            delivery, "provider_not_configured",
            FAILURE_MESSAGES["provider_not_configured"],
        )
        await db.commit()
        logger.info(
            "whatsapp_send_failed user=%s delivery=%s reason=provider_not_configured recipient=%s",
            user_id, delivery.id, mask_phone(delivery.recipient_phone),
        )
        raise ApiError(503, "provider_not_configured", FAILURE_MESSAGES["provider_not_configured"])

    filename = email_service.attachment_filename(report)

    # Stage 1: media upload (failures here never reach message submission).
    delivery.status = "uploading_media"
    await db.commit()
    try:
        media_id = await upload_media(pdf_bytes=pdf_bytes, filename=filename)
    except ProviderSubmissionError as exc:
        _fail_delivery(delivery, exc.code, f"media_upload: {exc.detail or FAILURE_MESSAGES.get(exc.code)}")
        await db.commit()
        status_code = 503 if exc.code in ("provider_timeout", "provider_unavailable", "provider_rate_limited") else 502
        logger.info("whatsapp_send_failed user=%s delivery=%s reason=%s stage=media_upload", user_id, delivery.id, exc.code)
        raise ApiError(status_code, exc.code, FAILURE_MESSAGES.get(exc.code, "WhatsApp media upload failed."))
    delivery.provider_media_id = media_id
    await db.commit()

    # Stage 2: message submission.
    delivery.status = "sending"
    await db.commit()
    try:
        wamid = await submit_message(
            report=report,
            recipient_digits=delivery.recipient_phone,
            media_id=media_id,
            filename=filename,
            user_message=delivery.message,
            language=getattr(delivery, "language", None) or "en",
        )
    except ProviderSubmissionError as exc:
        _fail_delivery(delivery, exc.code, f"message_submission: {exc.detail or FAILURE_MESSAGES.get(exc.code)}")
        await db.commit()
        status_code = 503 if exc.code in ("provider_timeout", "provider_unavailable", "provider_rate_limited") else 502
        logger.info("whatsapp_send_failed user=%s delivery=%s reason=%s stage=message_submission", user_id, delivery.id, exc.code)
        raise ApiError(status_code, exc.code, FAILURE_MESSAGES.get(exc.code, "WhatsApp message submission failed."))

    delivery.status = "accepted_by_provider"
    delivery.provider_message_id = wamid
    delivery.failure_reason = None
    delivery.failure_detail = None
    await db.commit()
    await db.refresh(delivery)
    logger.info(
        "whatsapp_accepted user=%s delivery=%s provider_message=%s recipient=%s",
        user_id, delivery.id, wamid, mask_phone(delivery.recipient_phone),
    )
    return delivery


# ---------------------------------------------------------------------------
# Queries + webhooks
# ---------------------------------------------------------------------------


def delivery_public(delivery: WhatsAppDelivery) -> dict:
    return {
        "id": delivery.id,
        "user_id": delivery.user_id,
        "report_id": delivery.report_id,
        "recipient_phone": display_phone(delivery.recipient_phone),
        "message": delivery.message,
        "provider": delivery.provider,
        "provider_message_id": delivery.provider_message_id,
        "provider_media_id": delivery.provider_media_id,
        "language": getattr(delivery, "language", None) or "en",
        "template_name": delivery.template_name,
        "status": delivery.status,
        "failure_reason": delivery.failure_reason,
        "failure_detail": delivery.failure_detail,
        "retry_count": delivery.retry_count,
        "retry_of_id": delivery.retry_of_id,
        "created_at": delivery.created_at.isoformat() if delivery.created_at else None,
        "submitted_at": delivery.submitted_at.isoformat() if delivery.submitted_at else None,
        "delivered_at": delivery.delivered_at.isoformat() if delivery.delivered_at else None,
        "read_at": delivery.read_at.isoformat() if delivery.read_at else None,
        "updated_at": delivery.updated_at.isoformat() if delivery.updated_at else None,
    }


async def list_deliveries(
    db: AsyncSession, *, user_id: str, report_id: str | None = None
) -> list[WhatsAppDelivery]:
    stmt = (
        select(WhatsAppDelivery)
        .where(WhatsAppDelivery.user_id == user_id)
        .order_by(WhatsAppDelivery.created_at.desc())
    )
    if report_id:
        stmt = stmt.where(WhatsAppDelivery.report_id == report_id)
    return list((await db.scalars(stmt)).all())


async def get_owned_delivery(
    db: AsyncSession, *, user_id: str, delivery_id: str
) -> WhatsAppDelivery:
    delivery = await db.get(WhatsAppDelivery, delivery_id)
    if delivery is None or delivery.user_id != user_id:
        raise not_found("Delivery")
    return delivery


def verify_webhook_signature(*, secret: str, signature_header: str, body: bytes) -> bool:
    """Verify Meta's `X-Hub-Signature-256` (HMAC-SHA256 hex) header."""
    if not secret or not signature_header:
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature_header.strip(), expected)


def verify_webhook_token(provided: str | None) -> bool:
    """GET handshake: Meta echoes `hub.verify_token` which must match ours."""
    expected = get_settings().whatsapp_webhook_verify_token
    if not expected or not provided:
        return False
    return hmac.compare_digest(provided, expected)


_EVENT_RANK = {
    "accepted_by_provider": 10,
    "sent": 20,
    "delivered": 30,
    "read": 40,
}


def _event_time(timestamp: str | int | None) -> datetime:
    try:
        return datetime.fromtimestamp(int(timestamp), tz=timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return _now()


async def process_provider_event(
    db: AsyncSession,
    *,
    provider: str,
    provider_event_id: str,
    event_type: str,
    provider_message_id: str | None,
    timestamp: str | int | None = None,
) -> dict:
    """Idempotently apply one verified provider status event."""
    existing = await db.scalar(
        select(WhatsAppDeliveryEvent).where(
            WhatsAppDeliveryEvent.provider_event_id == provider_event_id
        )
    )
    if existing is not None:
        return {"duplicate": True, "delivery_id": existing.delivery_id, "status": None}

    delivery = None
    if provider_message_id:
        delivery = await db.scalar(
            select(WhatsAppDelivery)
            .where(WhatsAppDelivery.provider_message_id == provider_message_id)
            .order_by(WhatsAppDelivery.created_at.desc())
            .limit(1)
        )
    event = WhatsAppDeliveryEvent(
        delivery_id=delivery.id if delivery else None,
        provider=provider,
        provider_event_id=provider_event_id,
        event_type=event_type,
    )
    db.add(event)

    if delivery is not None and delivery.status not in ("cancelled",):
        when = _event_time(timestamp)
        if event_type == "failed":
            if delivery.status != "read":
                delivery.status = "failed"
                delivery.failure_reason = "provider_failed_event"
                delivery.failure_detail = FAILURE_MESSAGES["provider_failed_event"]
        elif event_type in _EVENT_RANK:
            if _EVENT_RANK[event_type] > _EVENT_RANK.get(delivery.status, 0):
                delivery.status = event_type
                if event_type == "delivered":
                    delivery.delivered_at = when
                    delivery.failure_reason = None
                    delivery.failure_detail = None
                elif event_type == "read":
                    delivery.read_at = when
                    if delivery.delivered_at is None:
                        delivery.delivered_at = when
                    delivery.failure_reason = None
                    delivery.failure_detail = None
                elif event_type == "sent":
                    delivery.failure_reason = None
                    delivery.failure_detail = None
    await db.commit()
    logger.info(
        "whatsapp_webhook_processed provider=%s type=%s delivery=%s duplicate=False",
        provider, event_type, delivery.id if delivery else "-",
    )
    return {
        "duplicate": False,
        "delivery_id": delivery.id if delivery else None,
        "status": delivery.status if delivery else None,
    }
