# Step 12 — Email Architecture

Real email delivery via **Resend** (official REST API), gated by an
explicit user-confirmation workflow. The MCP server and PDF service
were not rebuilt — Step 12 adds a delivery service, three tables,
REST endpoints, upgrades the Step 11 MCP tool, and wires the UI.

## Components

```
UI (EmailPreview modal) ──preview──► POST /api/v1/email/preview
                                     └► EmailDelivery(pending_confirmation)
                                        + EmailConfirmation(token hash, 10-min expiry)
UI button ──confirm──► POST /api/v1/email/confirm   (marks confirmed_at; JWT only)
UI/MCP ──send──► email_service.send_email
                   ├─ idempotency replay check
                   ├─ token checks (user, confirmed, unexpired) + atomic consume
                   ├─ recipient/subject binding vs confirmed snapshot
                   ├─ load stored PDF (size + %PDF- checks; never regenerated)
                   ├─ submit_to_provider → Resend POST /emails (base64 attachment)
                   └─ accepted_by_provider (+message id) | failed(reason)
Resend ──signed webhook──► POST /api/v1/email/webhooks/resend
                             └► EmailDeliveryEvent (unique event id) → delivered/bounced/failed
```

| Piece | File |
|---|---|
| Service (templates, provider, lifecycle, webhooks) | `backend/app/services/email_service.py` |
| Models | `backend/app/database/models/email_delivery.py` (+ migration `f3c4d5e6f7a8`) |
| REST | `backend/app/api/routes/email.py`, `app/schemas/email.py` |
| MCP tool | `backend/mcp_server/tools/delivery_tools.py` (upgraded, Step 11) |
| LangGraph | `prepare_email_preview` in `mcp_server/langgraph_adapter.py` (preview only) |
| UI | `frontend/src/components/reports/EmailPreview.tsx` (real flow), `ReportActions.tsx` (per-report mail button), `lib/api.ts` |

## Confirmation model (the core safety property)

1. **Preview** (authenticated REST or LangGraph prep tool) creates a
   delivery in `pending_confirmation` plus a confirmation token:
   256-bit random, stored only as SHA-256 hash, expiring in 10 minutes,
   bound to user + report + recipient + subject snapshots.
2. **Confirm** is possible only via `POST /email/confirm` with the
   user's JWT — the UI's explicit "Confirm & send email" click. No MCP
   or LangGraph tool can confirm.
3. **Send** (REST or MCP) requires a confirmed, unexpired token and
   consumes it atomically (`UPDATE ... WHERE consumed_at IS NULL`);
   reuse → `confirmation_already_used`. Recipient/subject arguments
   must match the confirmed snapshot (manipulation → `invalid_argument`).

An LLM statement like "send this report" therefore has no effect:
without the UI confirm step, every send path returns
`confirmation_required`.

## Delivery statuses

`pending_confirmation → queued → sending → accepted_by_provider →
delivered` (provider event only). Terminal failures: `failed`
(with `failure_reason`), `bounced` (provider event), `cancelled`
(reserved). Acceptance is never presented as delivery in API or UI.

## Configuration status

No Resend credentials exist in this environment: sends record a
`failed` delivery with `provider_not_configured` and surface that
exact reason. Everything else (preview/confirm/history/webhooks) is
fully functional. See `step-12-email-provider-setup.md` to enable.
