# Step 12 — Email Integration Audit

## 1. Existing MCP implementation (Step 11, verified)

- `backend/mcp_server/` — FastMCP (official `mcp==1.30.0`) over
  Streamable HTTP on :8001; Bearer JWT validated in ASGI middleware;
  identity from auth contextvar, never from tool arguments.
- `send_policy_report_email` exists as an **inert contract**: validates
  recipient + report ownership/readiness, then returns
  `delivery_not_configured`. No email code, library or provider
  configuration exists anywhere in the repo (grep-verified).
- Tools delegate to existing services; envelope:
  `{success, tool_name, data|error_code, message, retryable}`.
- LangGraph adapter exposes read + report-generation tools only.

## 2. Existing email functionality

**None.** No SMTP, no provider SDK, no email endpoints, no delivery
records, no confirmation workflow. The frontend `EmailPreview`
component is a labelled non-functional stub (validates format,
explicitly sends nothing).

## 3. Reusable components (Step 12 builds on these, unchanged)

| Need | Existing piece |
|---|---|
| Report metadata + ownership | `report_service.get_owned_report` (404 for foreign ids) |
| PDF bytes | `storage_service.resolve_stored_path(report.storage_key)` + private flat storage |
| Report lifecycle | Step 10 `create_report`/`schedule_generation` (Step 12 never regenerates) |
| Auth context | Step 11 `AuthContext` (MCP) and `get_current_user` (REST) — same JWTs |
| Envelope + error mapping | `mcp_server/errors.py`, `app.core.exceptions` |
| Config | `app.core.config.Settings` (env-driven) — email settings added there |
| Frontend shell | `EmailPreview.tsx` modal skeleton, `ReportActions` report history, `api.ts` service layer |

## 4. Missing functionality (this step)

1. Email provider client (real API; §2) + HTML/text templates.
2. Delivery + confirmation records (new tables, one additive migration).
3. Confirmation workflow: preview → confirm → send, single-use expiring
   tokens bound to user+report+recipient+subject+message.
4. REST endpoints (preview/confirm/send/list/get/webhook).
5. MCP tool upgrade: requires a *confirmed* confirmation; agent cannot
   confirm (LangGraph gets preview-preparation only).
6. Webhook receiver with signature verification + idempotent processing.
7. Frontend real flow + delivery history; tests + evaluation.

## 5. Recommended provider

**Resend** (official REST API over HTTPS, called with the already-present
`httpx` — no new dependency): API-key auth, attachment support
(base64 PDF), signed webhooks (Svix scheme), generous free tier,
production-grade deliverability. Gmail API (Google OAuth + workspace
constraints) and Microsoft Graph (Azure app registration) carry heavier
setup; SES needs AWS account + sandbox-exit review. Full rationale in
`step-12-email-provider-setup.md`. **No credentials exist in this
environment**, so sends return `provider_not_configured` until
`RESEND_API_KEY` + a verified `EMAIL_FROM` are configured — implemented
end-to-end, honestly inert without configuration.

## 6. Authentication approach

- REST: existing user JWT (`get_current_user`) for preview/confirm/send/list.
- MCP: Step 11 Bearer-JWT middleware; identity from auth context.
- Provider: `RESEND_API_KEY` env var (server-side only), `Authorization:
  Bearer …` header; webhook shared secret `RESEND_WEBHOOK_SECRET`.
- Confirmation tokens: 256-bit random, stored SHA-256-hashed,
  10-minute expiry, single-use, bound to user+report+recipient+content.

## 7. Delivery architecture

```
UI ──preview──► POST /email/preview ──creates──► EmailDelivery(pending_confirmation)
                                                + EmailConfirmation(token hash, expires)
UI ──click────► POST /email/confirm ──marks confirmed_at (user JWT only)
UI/MCP ─send──► POST /email/send  or  mcp send_policy_report_email(confirmation_id)
                  └─ validate confirmed+unexpired+unconsumed (atomic consume)
                  └─ email_service → Resend API (PDF attachment, size-checked)
                  └─ accepted_by_provider (+provider_message_id) | failed(reason)
Resend ─webhook─► POST /email/webhooks/resend (Svix verify) ─► delivered/bounced/failed
```

Accepted ≠ delivered: UI wording distinguishes them; `delivered` is set
only from provider events.

## 8. Security requirements

Ownership checks on every path; confirmation cannot be minted or
confirmed by LLM tool calls (LangGraph adapter gets preview-only; the
MCP send tool requires a token only the REST confirm endpoint can
activate); recipient/report/content binding prevents token reuse or
redirection; idempotency via single-use consumption + optional
`Idempotency-Key`; rate limiting on send; webhook signature
verification with replay tolerance; audit logs with ids/status only —
never tokens, credentials, addresses in bulk logs (recipient stored in
DB for the owner's history, as required for delivery tracking), or
report content.
