# Step 13 — WhatsApp Integration Audit

Audit conducted before any Step 13 code was written. Everything below
was verified by reading the existing code (Steps 10–12).

## Existing MCP implementation (Step 11)

- `backend/mcp_server/` — Streamable HTTP on :8001, JWT auth resolved
  by middleware into a contextvar; cores take `user_id` from auth
  context only, never from tool arguments (`dependencies.py`
  `@enveloped` + `call_tool`).
- 8 tools registered in `server.py`; `tools/delivery_tools.py` holds
  tools 7–8. Foreign resource ids uniformly return
  `resource_not_found` (no existence leakage).
- LangGraph adapter (`langgraph_adapter.py`) binds read/report tools
  plus Step 12's `prepare_email_preview`; deliberately no send/confirm
  tools.

## Existing delivery architecture (Step 12, to be mirrored)

- `app/services/email_service.py` — preview → confirm → send lifecycle
  over dedicated tables (`email_deliveries`, `email_confirmations`,
  `email_delivery_events`; migration `f3c4d5e6f7a8`).
- Confirmation tokens: 256-bit random, SHA-256-hashed at rest,
  10-minute expiry, bound to user+report+recipient+content snapshot,
  atomic single-use consumption, recipient-manipulation guard.
- REST surface `/api/v1/email/*` with per-user rate limit and optional
  `Idempotency-Key`; provider acceptance (`accepted_by_provider`) is
  never presented as delivery; `delivered` only from verified webhooks.
- `owned_ready_report()` in `email_service` — owner + `ready` +
  stored-file check reused by WhatsApp (never regenerates reports).
- Honest `provider_not_configured` behaviour when credentials absent.

## Existing WhatsApp functionality

- **MCP**: `send_policy_report_whatsapp` is an inert Step 13 contract:
  regex-validates the phone, checks report ownership/readiness, then
  always returns `delivery_not_configured` (never sends).
- **Frontend**: `WhatsAppPreview.tsx` is a Step 2 stub — phone +
  optional message + delivery-method select; on confirm it only shows
  "not connected in this development stage". `ReportActions.tsx` opens
  it via a generic (not per-report) "Send via WhatsApp" button.
- **Backend**: no WhatsApp service, routes, models, config, or
  provider code exists (grep-verified). No credentials in env.

## Missing WhatsApp functionality (this step)

1. Meta WhatsApp Cloud API client: media upload + document/template
   message submission, Meta error-code mapping.
2. Dedicated `whatsapp_*` tables + migration (delivery, confirmation,
   event), reusing the Step 12 lifecycle pattern.
3. REST endpoints `/api/v1/whatsapp/{preview,confirm,send,deliveries,
   webhook}` incl. the `GET` webhook-verification handshake.
4. MCP tool upgrade: confirmation-gated real send (same guarantees as
   email); LangGraph `prepare_whatsapp_preview` (preview only).
5. Frontend: real per-report WhatsApp flow replacing the stub.
6. Tests + evaluation doc + screenshots.

## Recommended provider

**Meta WhatsApp Business Platform — Cloud API** (official, direct):
first-party REST API, media upload + document messages, template
messages for outside-window sends, status webhooks (sent/delivered/
read/failed) with `X-Hub-Signature-256` HMAC verification, free test
number tier. A BSP (Twilio/360dialog/etc.) adds a middleman + per-
message markup and is only justified for multi-number scale or
existing BSP contracts — neither applies here. See
`step-13-whatsapp-provider-setup.md`.

## Authentication requirements

- Server→Meta: Bearer access token (system user token recommended)
  + phone-number ID from env; app secret only for webhook HMAC.
- User→backend/MCP: existing JWT (unchanged). Identity for delivery
  always from auth context; phone numbers are delivery targets, not
  identities.

## Media delivery approach

Upload the exact stored Step 10 PDF via
`POST /{phone-number-id}/media` (multipart, `application/pdf`),
then send a document message referencing the returned media id
(within the 24-hour customer-service window) **or** an approved
template message with a document header (outside the window).
No public/permanent report URLs; no regeneration. Upload failures
are recorded distinctly from message-submission failures.

## Security requirements

- Explicit, single-use, expiring user confirmation (mirror of Step
  12) — the LLM can never authorize a send.
- International phone normalization (E.164-like; Meta `to` = digits
  without `+`); invalid/incomplete numbers rejected; numbers never
  logged in full (masked in logs).
- Owner-scoped reports/deliveries/tokens everywhere; recipient
  binding vs confirmed snapshot.
- Webhook signature verification (`X-Hub-Signature-256`), GET
  verification-token handshake, duplicate-event dedupe.
- Idempotency keys + atomic token consumption + per-user rate limit.
- Credentials in env only; no unofficial WhatsApp Web automation.
