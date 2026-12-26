"""Delivery tools (Step 11 contract → Step 12 email, Step 13 WhatsApp).

Both send tools perform real delivery **only** against a confirmed,
unexpired, single-use confirmation created through the authenticated
preview/confirm flow (REST UI). The LLM/tool caller cannot mint or
confirm tokens: missing/unconfirmed tokens are rejected with
`confirmation_required`. Recipient (and subject/message) must match
the confirmed snapshot. Provider acceptance is reported as such —
never upgraded to "delivered"/"read" without provider events.
"""

import re
from typing import TYPE_CHECKING

from app.core.exceptions import ApiError
from app.services import email_service, whatsapp_service

from mcp_server.dependencies import call_tool, db_session, enveloped, validate_id
from mcp_server.errors import McpToolError, invalid_argument, success
from mcp_server.schemas import EmailArg, IdArg, MessageArg, PhoneArg, SubjectArg

if TYPE_CHECKING:
    from mcp.server.mcpserver import MCPServer

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_RETRYABLE_CODES = {
    "provider_timeout": True,
    "provider_unavailable": True,
    "provider_rate_limited": True,
    "provider_not_configured": False,
    "provider_auth_failed": False,
    "provider_rejected": False,
    "confirmation_required": False,
    "confirmation_expired": False,
    "confirmation_already_used": False,
    "media_upload_failed": True,
    "message_submission_failed": True,
}


def _translate(exc: ApiError) -> McpToolError:
    code = exc.code
    if code == "validation_error":
        code = "invalid_argument"
    if exc.status_code == 404:
        code = "resource_not_found"
    retryable = _RETRYABLE_CODES.get(code, exc.status_code >= 500)
    return McpToolError(code, exc.message, retryable=retryable)


def _validate_email(value: str) -> str:
    cleaned = (value or "").strip()
    if not _EMAIL_RE.match(cleaned) or len(cleaned) > 254:
        raise invalid_argument("recipient_email is not a valid email address.")
    return cleaned


@enveloped("send_policy_report_email")
async def send_policy_report_email(
    *,
    user_id: str,
    report_id: str,
    recipient_email: str,
    confirmation_token: str | None = None,
    subject: str | None = None,
    message: str | None = None,
) -> dict:
    """Tool 7 core (Step 12): send only against a confirmed token."""
    recipient = _validate_email(recipient_email)
    report_id = validate_id(report_id, "report_id")
    if not (confirmation_token or "").strip():
        raise McpToolError(
            "confirmation_required",
            "Email sending requires explicit user confirmation. Ask the user "
            "to review the email preview and confirm in PolicyLens first; "
            "then retry with the confirmation token from that flow.",
        )
    try:
        async with db_session() as db:
            confirmation = await email_service.load_confirmation(
                db, user_id=user_id, confirmation_token=confirmation_token
            )
            if confirmation.report_id != report_id:
                raise McpToolError(
                    "invalid_argument",
                    "report_id does not match the confirmed email preview.",
                )
            delivery = await email_service.send_email(
                db,
                user_id=user_id,
                confirmation_token=confirmation_token,
                recipient_email=recipient,
                subject=subject,
            )
    except ApiError as exc:
        raise _translate(exc)
    data = email_service.delivery_public(delivery)
    return success(
        "send_policy_report_email",
        data,
        "The email provider accepted the message. Delivery confirmation "
        "is pending provider events; this is not yet proof of delivery.",
    )


@enveloped("send_policy_report_whatsapp")
async def send_policy_report_whatsapp(
    *,
    user_id: str,
    report_id: str,
    recipient_phone: str,
    confirmation_token: str | None = None,
    confirmation_id: str | None = None,
    message: str | None = None,
) -> dict:
    """Tool 8 core (Step 13): send only against a confirmed token.

    `confirmation_id` is accepted as an alias for `confirmation_token`.
    """
    token = (confirmation_token or confirmation_id or "").strip()
    try:
        digits = whatsapp_service.normalize_phone(recipient_phone or "")
    except ApiError:
        raise invalid_argument(
            "recipient_phone must be a complete international phone number "
            "including country code, e.g. +919876543210."
        )
    report_id = validate_id(report_id, "report_id")
    if not token:
        raise McpToolError(
            "confirmation_required",
            "WhatsApp sending requires explicit user confirmation. Ask the user "
            "to review the WhatsApp preview and confirm in PolicyLens first; "
            "then retry with the confirmation token from that flow.",
        )
    try:
        async with db_session() as db:
            confirmation = await whatsapp_service.load_confirmation(
                db, user_id=user_id, confirmation_token=token
            )
            if confirmation.report_id != report_id:
                raise McpToolError(
                    "invalid_argument",
                    "report_id does not match the confirmed WhatsApp preview.",
                )
            if confirmation.recipient_phone != digits:
                raise McpToolError(
                    "invalid_argument",
                    "recipient_phone does not match the confirmed WhatsApp preview.",
                )
            delivery = await whatsapp_service.send_whatsapp(
                db,
                user_id=user_id,
                confirmation_token=token,
                recipient_phone=recipient_phone,
                message=message,
            )
    except ApiError as exc:
        raise _translate(exc)
    data = whatsapp_service.delivery_public(delivery)
    return success(
        "send_policy_report_whatsapp",
        data,
        "The WhatsApp provider accepted the message. sent/delivered/read "
        "statuses arrive via provider webhooks; acceptance is not yet "
        "proof that the recipient received it.",
    )


def register(mcp: "MCPServer") -> None:
    @mcp.tool(
        name="send_policy_report_email",
        description=(
            "Send a generated policy report PDF by email via the configured "
            "provider. REQUIRES a confirmation_token issued by the PolicyLens "
            "preview flow AND explicitly confirmed by the user in the app "
            "(single-use, expires in ~10 minutes, bound to this report + "
            "recipient). Without it the call is rejected with "
            "confirmation_required — you cannot authorize sending yourself. "
            "Returns provider acceptance (not confirmed delivery)."
        ),
    )
    async def _send_email_tool(
        report_id: IdArg,
        recipient_email: EmailArg,
        confirmation_token: str | None = None,
        subject: SubjectArg = None,
        message: MessageArg = None,
    ) -> dict:
        return await call_tool(
            "send_policy_report_email", send_policy_report_email,
            report_id=report_id, recipient_email=recipient_email,
            confirmation_token=confirmation_token,
            subject=subject, message=message,
        )

    @mcp.tool(
        name="send_policy_report_whatsapp",
        description=(
            "Send a generated policy report PDF via WhatsApp (Meta Cloud API: "
            "media upload + document/template message). REQUIRES a "
            "confirmation_token issued by the PolicyLens preview flow AND "
            "explicitly confirmed by the user in the app (single-use, expires "
            "in ~10 minutes, bound to this report + recipient number). Without "
            "it the call is rejected with confirmation_required — you cannot "
            "authorize sending yourself. Returns provider acceptance (not "
            "confirmed delivery)."
        ),
    )
    async def _send_whatsapp_tool(
        report_id: IdArg,
        recipient_phone: PhoneArg,
        confirmation_token: str | None = None,
        confirmation_id: str | None = None,
        message: MessageArg = None,
    ) -> dict:
        return await call_tool(
            "send_policy_report_whatsapp", send_policy_report_whatsapp,
            report_id=report_id, recipient_phone=recipient_phone,
            confirmation_token=confirmation_token,
            confirmation_id=confirmation_id, message=message,
        )
