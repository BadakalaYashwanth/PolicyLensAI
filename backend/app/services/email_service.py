"""Email delivery service (Step 12).

Real provider integration (Resend REST API) behind a confirmation
workflow: nothing is sent until an authenticated user has previewed
and explicitly confirmed the exact report+recipient+content, via a
single-use expiring token. Provider acceptance is recorded as
`accepted_by_provider`; `delivered` is set only from verified
provider webhook events.

Without provider configuration (`RESEND_API_KEY` unset) sends fail
honestly as `provider_not_configured` — delivery is never simulated
and success is never claimed without a provider response.
"""

import base64
import hashlib
import hmac
import html
import logging
import re
import secrets
import time
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ApiError, conflict, not_found, validation_failed
from app.database.models.email_delivery import (
    EmailConfirmation,
    EmailDelivery,
    EmailDeliveryEvent,
)
from app.database.models.report import Report
from app.services import report_service, storage_service

logger = logging.getLogger("policylens.email")

DEFAULT_SUBJECT = "Your PolicyLens AI Insurance Analysis Report"
RESEND_API_URL = "https://api.resend.com/emails"
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_WEBHOOK_TOLERANCE_SECONDS = 300

FAILURE_MESSAGES = {
    "provider_not_configured": "Email delivery is not configured on the server yet. Nothing was sent.",
    "provider_auth_failed": "The email provider rejected the server credentials. Nothing was delivered.",
    "provider_timeout": "The email provider did not respond in time. Please retry.",
    "provider_unavailable": "The email provider is temporarily unavailable. Please retry.",
    "provider_rate_limited": "The email provider rate-limited the request. Please retry shortly.",
    "provider_rejected": "The email provider rejected this email (invalid recipient or content). Nothing was delivered.",
    "attachment_too_large": "The report attachment exceeds the maximum email size.",
    "invalid_report_file": "The generated report file is missing or corrupted and cannot be attached.",
    "provider_failed_event": "The provider reported a delivery failure for this email.",
    "provider_complained": "The provider reported a complaint for this email.",
}


class ProviderSubmissionError(Exception):
    def __init__(self, code: str, *, detail: str | None = None):
        super().__init__(FAILURE_MESSAGES.get(code, code))
        self.code = code
        self.detail = detail


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _is_expired(confirmation: EmailConfirmation) -> bool:
    expires = _aware(confirmation.expires_at)
    return expires is not None and _now() > expires


def hash_confirmation_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def validate_recipient(email: str) -> str:
    cleaned = (email or "").strip()
    if len(cleaned) > 254 or not _EMAIL_RE.match(cleaned):
        raise validation_failed("Recipient does not look like a valid email address.")
    return cleaned


def attachment_filename(report: Report) -> str:
    return f"policylens-{report.report_type or 'full'}-report-v{report.version or 1}.pdf"


def load_report_bytes(report: Report) -> bytes:
    """Read the exact stored PDF (never regenerated) with integrity checks."""
    settings = get_settings()
    if not report.storage_key:
        raise conflict("report_not_ready", "This report is not ready for delivery yet.")
    path = storage_service.resolve_stored_path(report.storage_key)
    if path is None or not path.exists():
        raise conflict("invalid_report_file", FAILURE_MESSAGES["invalid_report_file"])
    data = path.read_bytes()
    if len(data) > settings.email_max_attachment_mb * 1024 * 1024:
        raise ApiError(422, "attachment_too_large", FAILURE_MESSAGES["attachment_too_large"])
    if not data.startswith(b"%PDF-"):
        raise conflict("invalid_report_file", FAILURE_MESSAGES["invalid_report_file"])
    return data


async def owned_ready_report(db: AsyncSession, *, user_id: str, report_id: str) -> Report:
    report = await report_service.get_owned_report(db, report_id=report_id, owner_id=user_id)
    if report.status != "ready" or not report.storage_key:
        raise conflict("report_not_ready", "This report is not ready for delivery yet.")
    return report


# --------------------------------------------------------------------------
# Templates (no invented findings — generic, spec-approved copy)
# --------------------------------------------------------------------------


def build_email_content(
    *, subject: str, user_message: str | None, language: str = "en", kind: str = "full"
) -> tuple[str, str]:
    note = (user_message or "").strip()
    if language and language != "en":
        # Step 14: fully localized body; the sender's own note is appended
        # under a localized label. Subject was localized at preview time.
        from app.services.translation_service import DELIVERY_STRINGS, localized_delivery

        text_body = localized_delivery(language, kind)["body"]
        if note:
            text_body += f"\n\n{DELIVERY_STRINGS['from_sender'][language]}\n{note}"
        html_body = (
            "<!doctype html><html><body style=\"font-family: Arial, Helvetica, sans-serif; "
            "color: #1a2733; line-height: 1.55;\">"
            + "".join(
                f"<p>{html.escape(line)}</p>" if line else "<p>&nbsp;</p>"
                for line in text_body.split("\n")
            )
            + "</body></html>"
        )
        return html_body, text_body
    text_lines = [
        "Hello,",
        "",
        "Your insurance policy analysis report generated using PolicyLens AI is ready.",
        "",
        "The report includes:",
        "- Policy overview.",
        "- Pros and Cons.",
        "- Important exclusions.",
        "- Waiting periods.",
        "- Policy restrictions.",
        "- Questions to Ask.",
        "- Supporting policy references.",
        "",
        "Please review the attached report.",
    ]
    if note:
        text_lines += ["", "Message from the sender:", note]
    text_lines += ["", "Regards,", "PolicyLens AI"]
    text_body = "\n".join(text_lines)

    items = "".join(
        f"<li>{html.escape(line.lstrip('- '))}</li>"
        for line in [
            "- Policy overview.",
            "- Pros and Cons.",
            "- Important exclusions.",
            "- Waiting periods.",
            "- Policy restrictions.",
            "- Questions to Ask.",
            "- Supporting policy references.",
        ]
    )
    note_html = (
        f"<p><strong>Message from the sender:</strong></p><p>{html.escape(note)}</p>"
        if note
        else ""
    )
    html_body = f"""<!doctype html>
<html><body style="font-family: Arial, Helvetica, sans-serif; color: #1a2733; line-height: 1.55;">
<p>Hello,</p>
<p>Your insurance policy analysis report generated using PolicyLens AI is ready.</p>
<p>The report includes:</p>
<ul>{items}</ul>
<p>Please review the attached report.</p>
{note_html}
<p>Regards,<br/>PolicyLens AI</p>
</body></html>"""
    return html_body, text_body


# --------------------------------------------------------------------------
# Provider submission (Resend REST API via httpx; transport injectable in tests)
# --------------------------------------------------------------------------


async def _post_to_provider(payload: dict) -> tuple[int, dict]:
    settings = get_settings()
    async with httpx.AsyncClient(timeout=settings.email_send_timeout_seconds) as client:
        resp = await client.post(
            RESEND_API_URL,
            json=payload,
            headers={"Authorization": f"Bearer {settings.resend_api_key}"},
        )
        try:
            body = resp.json()
        except ValueError:
            body = {}
        return resp.status_code, body


async def submit_to_provider(
    *,
    recipient: str,
    subject: str,
    html_body: str,
    text_body: str,
    attachment_name: str,
    pdf_bytes: bytes,
) -> str:
    """Submit one email; returns the provider message id.

    Raises ProviderSubmissionError with a safe code — provider
    internals only ever reach server logs (status codes), never clients.
    """
    settings = get_settings()
    if settings.email_provider != "resend" or not settings.resend_api_key:
        raise ProviderSubmissionError("provider_not_configured")
    payload = {
        "from": settings.email_from,
        "to": [recipient],
        "subject": subject,
        "html": html_body,
        "text": text_body,
        "attachments": [
            {
                "filename": attachment_name,
                "content": base64.b64encode(pdf_bytes).decode(),
            }
        ],
    }
    try:
        status, body = await _post_to_provider(payload)
    except (httpx.TimeoutException, httpx.ConnectTimeout, httpx.ReadTimeout):
        logger.warning("email_provider_timeout")
        raise ProviderSubmissionError("provider_timeout")
    except httpx.HTTPError:
        logger.warning("email_provider_transport_error", exc_info=True)
        raise ProviderSubmissionError("provider_unavailable")

    if status in (200, 201) and body.get("id"):
        return str(body["id"])
    if status in (401, 403):
        logger.warning("email_provider_auth_failed status=%d", status)
        raise ProviderSubmissionError("provider_auth_failed")
    if status == 429:
        raise ProviderSubmissionError("provider_rate_limited")
    if status >= 500:
        logger.warning("email_provider_error status=%d", status)
        raise ProviderSubmissionError("provider_unavailable")
    detail = None
    if isinstance(body, dict):
        detail = str(body.get("name") or body.get("message") or "")[:200] or None
    logger.warning("email_provider_rejected status=%d detail=%s", status, detail)
    raise ProviderSubmissionError("provider_rejected", detail=detail)


# --------------------------------------------------------------------------
# Confirmation workflow
# --------------------------------------------------------------------------


async def preview_email(
    db: AsyncSession,
    *,
    user_id: str,
    report_id: str,
    recipient_email: str,
    subject: str | None = None,
    message: str | None = None,
    retry_of_delivery_id: str | None = None,
    language: str | None = None,
) -> dict:
    """Create a pending delivery + single-use confirmation token."""
    from app.services.translation_service import localized_delivery, validate_language

    settings = get_settings()
    recipient = validate_recipient(recipient_email)
    final_message = (message or "").strip() or None
    if final_message and len(final_message) > 2000:
        raise validation_failed("Message is too long.")

    report = await owned_ready_report(db, user_id=user_id, report_id=report_id)
    # Step 14: explicit choice wins; otherwise the report's language.
    effective_language = validate_language(language or getattr(report, "language", None))
    kind = report.report_type or "full"
    localized = localized_delivery(effective_language, kind) if effective_language != "en" else None
    final_subject = (subject or "").strip() or (localized["subject"] if localized else DEFAULT_SUBJECT)
    if len(final_subject) > 300:
        raise validation_failed("Subject is too long.")
    pdf_bytes = load_report_bytes(report)  # size/type checks fail fast at preview

    retry_count = 0
    if retry_of_delivery_id:
        parent = await db.get(EmailDelivery, retry_of_delivery_id)
        if parent is None or parent.user_id != user_id:
            raise not_found("Delivery")
        retry_count = int(parent.retry_count or 0) + 1

    delivery = EmailDelivery(
        user_id=user_id,
        report_id=report.id,
        recipient_email=recipient,
        subject=final_subject,
        message=final_message,
        language=effective_language,
        provider=settings.email_provider,
        status="pending_confirmation",
        retry_count=retry_count,
        retry_of_id=retry_of_delivery_id,
    )
    db.add(delivery)
    await db.flush()

    token = secrets.token_urlsafe(32)
    confirmation = EmailConfirmation(
        token_hash=hash_confirmation_token(token),
        user_id=user_id,
        delivery_id=delivery.id,
        report_id=report.id,
        recipient_email=recipient,
        subject=final_subject,
        expires_at=_now() + timedelta(minutes=settings.email_confirmation_ttl_minutes),
    )
    db.add(confirmation)
    await db.commit()
    await db.refresh(delivery)
    await db.refresh(confirmation)

    logger.info(
        "email_preview_created user=%s report=%s delivery=%s",
        user_id, report.id, delivery.id,
    )
    return {
        "delivery_id": delivery.id,
        "confirmation_token": token,
        "expires_at": confirmation.expires_at.isoformat(),
        "preview": {
            "report_id": report.id,
            "attachment_filename": attachment_filename(report),
            "attachment_size_bytes": len(pdf_bytes),
            "recipient_email": recipient,
            "subject": final_subject,
            # Preview shows the composed body for localized deliveries so
            # the user confirms exactly what will be sent.
            "message": (
                build_email_content(
                    subject=final_subject, user_message=final_message,
                    language=effective_language, kind=kind,
                )[1]
                if effective_language != "en"
                else final_message
            ),
            "language": effective_language,
        },
    }


async def load_confirmation(
    db: AsyncSession, *, user_id: str, confirmation_token: str
) -> EmailConfirmation:
    token = (confirmation_token or "").strip()
    if not token:
        raise ApiError(
            409, "confirmation_required",
            "Email sending requires an explicit confirmation from the preview step.",
        )
    confirmation = await db.scalar(
        select(EmailConfirmation).where(
            EmailConfirmation.token_hash == hash_confirmation_token(token)
        )
    )
    if confirmation is None or confirmation.user_id != user_id:
        raise not_found("Confirmation")
    return confirmation


async def confirm_email(
    db: AsyncSession, *, user_id: str, confirmation_token: str
) -> EmailDelivery:
    """Mark a preview confirmation as explicitly confirmed (idempotent)."""
    confirmation = await load_confirmation(
        db, user_id=user_id, confirmation_token=confirmation_token
    )
    if confirmation.consumed_at is not None:
        raise conflict("confirmation_already_used", "This confirmation has already been used to send an email.")
    if _is_expired(confirmation):
        raise conflict("confirmation_expired", "This confirmation has expired. Preview the email again.")
    if confirmation.confirmed_at is None:
        confirmation.confirmed_at = _now()
        await db.commit()
        await db.refresh(confirmation)
    delivery = await db.get(EmailDelivery, confirmation.delivery_id)
    assert delivery is not None
    return delivery


async def send_email(
    db: AsyncSession,
    *,
    user_id: str,
    confirmation_token: str,
    recipient_email: str | None = None,
    subject: str | None = None,
    idempotency_key: str | None = None,
) -> EmailDelivery:
    """Consume a confirmed token and submit to the provider.

    Recipient/subject arguments, when supplied, must match the bound
    confirmation snapshot (recipient-manipulation guard).
    """
    # Idempotency replay: same key returns the original delivery.
    if idempotency_key:
        existing = await db.scalar(
            select(EmailDelivery).where(
                EmailDelivery.user_id == user_id,
                EmailDelivery.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            return existing

    confirmation = await load_confirmation(
        db, user_id=user_id, confirmation_token=confirmation_token
    )
    if recipient_email and recipient_email.strip() != confirmation.recipient_email:
        raise validation_failed(
            "Recipient does not match the confirmed email preview. "
            "Preview again for a different recipient."
        )
    if subject and subject.strip() != confirmation.subject:
        raise validation_failed(
            "Subject does not match the confirmed email preview. "
            "Preview again with the intended subject."
        )
    if confirmation.consumed_at is not None:
        raise conflict("confirmation_already_used", "This confirmation has already been used to send an email.")
    if confirmation.confirmed_at is None:
        raise ApiError(
            409, "confirmation_required",
            "The email has not been confirmed yet. Review the preview and confirm first.",
        )
    if _is_expired(confirmation):
        raise conflict("confirmation_expired", "This confirmation has expired. Preview the email again.")

    # Atomic single-use consumption.
    now = _now()
    result = await db.execute(
        update(EmailConfirmation)
        .where(
            EmailConfirmation.id == confirmation.id,
            EmailConfirmation.consumed_at.is_(None),
        )
        .values(consumed_at=now)
    )
    if result.rowcount != 1:
        await db.rollback()
        raise conflict("confirmation_already_used", "This confirmation has already been used to send an email.")
    await db.commit()

    delivery = await db.get(EmailDelivery, confirmation.delivery_id)
    assert delivery is not None
    delivery.idempotency_key = idempotency_key
    delivery.status = "sending"
    delivery.submitted_at = now
    await db.commit()

    try:
        report = await owned_ready_report(db, user_id=user_id, report_id=confirmation.report_id)
        pdf_bytes = load_report_bytes(report)
    except ApiError as exc:
        delivery.status = "failed"
        delivery.failure_reason = exc.code
        delivery.failure_detail = exc.message
        await db.commit()
        raise

    html_body, text_body = build_email_content(
        subject=delivery.subject,
        user_message=delivery.message,
        language=getattr(delivery, "language", None) or "en",
        kind=report.report_type or "full",
    )
    try:
        message_id = await submit_to_provider(
            recipient=delivery.recipient_email,
            subject=delivery.subject,
            html_body=html_body,
            text_body=text_body,
            attachment_name=attachment_filename(report),
            pdf_bytes=pdf_bytes,
        )
    except ProviderSubmissionError as exc:
        delivery.status = "failed"
        delivery.failure_reason = exc.code
        delivery.failure_detail = exc.detail or FAILURE_MESSAGES.get(exc.code)
        await db.commit()
        status_code = 503 if exc.code in (
            "provider_not_configured", "provider_timeout",
            "provider_unavailable", "provider_rate_limited",
        ) else 502
        logger.info(
            "email_send_failed user=%s delivery=%s reason=%s",
            user_id, delivery.id, exc.code,
        )
        raise ApiError(status_code, exc.code, FAILURE_MESSAGES.get(exc.code, "Email submission failed."))

    delivery.status = "accepted_by_provider"
    delivery.provider_message_id = message_id
    delivery.failure_reason = None
    delivery.failure_detail = None
    await db.commit()
    await db.refresh(delivery)
    logger.info(
        "email_accepted user=%s delivery=%s provider_message=%s",
        user_id, delivery.id, message_id,
    )
    return delivery


# --------------------------------------------------------------------------
# Queries + webhooks
# --------------------------------------------------------------------------


def delivery_public(delivery: EmailDelivery) -> dict:
    return {
        "id": delivery.id,
        "user_id": delivery.user_id,
        "report_id": delivery.report_id,
        "recipient_email": delivery.recipient_email,
        "subject": delivery.subject,
        "message": delivery.message,
        "language": getattr(delivery, "language", None) or "en",
        "provider": delivery.provider,
        "provider_message_id": delivery.provider_message_id,
        "status": delivery.status,
        "failure_reason": delivery.failure_reason,
        "failure_detail": delivery.failure_detail,
        "retry_count": delivery.retry_count,
        "retry_of_id": delivery.retry_of_id,
        "created_at": delivery.created_at.isoformat() if delivery.created_at else None,
        "submitted_at": delivery.submitted_at.isoformat() if delivery.submitted_at else None,
        "delivered_at": delivery.delivered_at.isoformat() if delivery.delivered_at else None,
        "updated_at": delivery.updated_at.isoformat() if delivery.updated_at else None,
    }


async def list_deliveries(
    db: AsyncSession, *, user_id: str, report_id: str | None = None
) -> list[EmailDelivery]:
    stmt = (
        select(EmailDelivery)
        .where(EmailDelivery.user_id == user_id)
        .order_by(EmailDelivery.created_at.desc())
    )
    if report_id:
        stmt = stmt.where(EmailDelivery.report_id == report_id)
    return list((await db.scalars(stmt)).all())


async def get_owned_delivery(
    db: AsyncSession, *, user_id: str, delivery_id: str
) -> EmailDelivery:
    delivery = await db.get(EmailDelivery, delivery_id)
    if delivery is None or delivery.user_id != user_id:
        raise not_found("Delivery")
    return delivery


def verify_webhook_signature(
    *, secret: str, svix_id: str, svix_timestamp: str, svix_signature: str, body: bytes
) -> bool:
    """Verify a Svix-style webhook signature (Resend uses this scheme)."""
    if not secret or not svix_id or not svix_timestamp or not svix_signature:
        return False
    try:
        timestamp = int(svix_timestamp)
    except ValueError:
        return False
    if abs(int(time.time()) - timestamp) > _WEBHOOK_TOLERANCE_SECONDS:
        return False
    if secret.startswith("whsec_"):
        try:
            key = base64.b64decode(secret[len("whsec_"):])
        except Exception:
            return False
    else:
        key = secret.encode()
    signed = f"{svix_id}.{svix_timestamp}.".encode() + body
    expected = base64.b64encode(
        hmac.new(key, signed, hashlib.sha256).digest()
    ).decode()
    for part in svix_signature.split():
        version, _, signature = part.partition(",")
        if version == "v1" and hmac.compare_digest(signature, expected):
            return True
    return False


_EVENT_STATUS = {
    "email.delivered": "delivered",
    "email.bounced": "bounced",
    "email.failed": "failed",
    "email.complained": "failed",
}
_EVENT_FAILURE_REASON = {
    "email.bounced": "provider_bounced",
    "email.failed": "provider_failed_event",
    "email.complained": "provider_complained",
}


async def process_provider_event(
    db: AsyncSession,
    *,
    provider: str,
    provider_event_id: str,
    event_type: str,
    provider_message_id: str | None,
) -> dict:
    """Idempotently apply one verified provider event."""
    existing = await db.scalar(
        select(EmailDeliveryEvent).where(
            EmailDeliveryEvent.provider_event_id == provider_event_id
        )
    )
    if existing is not None:
        return {"duplicate": True, "delivery_id": existing.delivery_id, "status": None}

    delivery = None
    if provider_message_id:
        delivery = await db.scalar(
            select(EmailDelivery)
            .where(EmailDelivery.provider_message_id == provider_message_id)
            .order_by(EmailDelivery.created_at.desc())
            .limit(1)
        )
    event = EmailDeliveryEvent(
        delivery_id=delivery.id if delivery else None,
        provider=provider,
        provider_event_id=provider_event_id,
        event_type=event_type,
    )
    db.add(event)

    new_status = _EVENT_STATUS.get(event_type)
    if delivery is not None and new_status and delivery.status not in (
        "delivered", "bounced", "cancelled",
    ):
        delivery.status = new_status
        if new_status == "delivered":
            delivery.delivered_at = _now()
            delivery.failure_reason = None
            delivery.failure_detail = None
        elif new_status in ("bounced", "failed"):
            delivery.failure_reason = _EVENT_FAILURE_REASON.get(
                event_type, "provider_failed_event"
            )
            delivery.failure_detail = FAILURE_MESSAGES.get(
                delivery.failure_reason, "The provider reported a delivery failure."
            )
    await db.commit()
    logger.info(
        "email_webhook_processed provider=%s type=%s delivery=%s duplicate=False",
        provider, event_type, delivery.id if delivery else "-",
    )
    return {
        "duplicate": False,
        "delivery_id": delivery.id if delivery else None,
        "status": delivery.status if delivery else None,
    }
