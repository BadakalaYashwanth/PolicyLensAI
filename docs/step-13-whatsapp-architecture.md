# Step 13 — WhatsApp Architecture

Real WhatsApp delivery via the **Meta WhatsApp Business Platform
Cloud API** (official), gated by the same explicit-confirmation
workflow as Step 12 email. MCP server, PDF generation, and email
delivery were not rebuilt — Step 13 adds a delivery service, three
tables, REST endpoints, upgrades the Step 11 WhatsApp MCP tool, and
wires the UI.

## Components

```
UI (WhatsAppPreview modal) ──preview──► POST /api/v1/whatsapp/preview
                                        └► WhatsAppDelivery(pending_confirmation)
                                           + WhatsAppConfirmation(token hash, 10-min expiry)
UI button ──confirm──► POST /api/v1/whatsapp/confirm   (JWT only)
UI/MCP ──send──► whatsapp_service.send_whatsapp
                   ├─ idempotency replay check
                   ├─ token checks (user, confirmed, unexpired) + atomic consume
                   ├─ recipient/message binding vs confirmed snapshot
                   ├─ load stored PDF (size + %PDF- checks; never regenerated)
                   ├─ status=uploading_media → POST /{phone-id}/media (multipart)
                   ├─ status=sending → POST /{phone-id}/messages
                   │     document message (caption) or approved template
                   └─ accepted_by_provider (+wamid, +media id) | failed(reason, stage)
Meta ──signed webhook──► POST /api/v1/whatsapp/webhook
                           └► WhatsAppDeliveryEvent (unique composite id)
                              → sent / delivered / read / failed (monotonic)
Meta ──GET handshake──► GET /api/v1/whatsapp/webhook?hub.* (verify token)
```

| Piece | File |
|---|---|
| Service (phone normalization, Meta client, lifecycle, webhooks) | `backend/app/services/whatsapp_service.py` |
| Models | `backend/app/database/models/whatsapp_delivery.py` (+ migration `f5a6b7c8d9e0`) |
| REST | `backend/app/api/routes/whatsapp.py`, `app/schemas/whatsapp.py` |
| MCP tool | `backend/mcp_server/tools/delivery_tools.py` (upgraded, Step 11 contract) |
| LangGraph | `prepare_whatsapp_preview` in `mcp_server/langgraph_adapter.py` (preview only) |
| UI | `frontend/src/components/reports/WhatsAppPreview.tsx` (real flow), `ReportActions.tsx` (per-report WhatsApp button), `lib/api.ts` |

## Confirmation model (the core safety property)

Identical to Step 12: preview creates a `pending_confirmation`
delivery + 256-bit token (SHA-256 hashed at rest, 10-minute expiry,
bound to user + report + recipient + message). Only the authenticated
REST `confirm` can activate it; sends (REST or MCP) consume it
atomically and verify recipient/message against the snapshot. The
LangGraph agent can prepare previews but has no confirm/send tool —
an utterance like "send it on WhatsApp" authorizes nothing.

## Messaging modes

- **Document message (default)**: PDF uploaded as media, then sent as
  a document message with a caption built from the approved copy +
  the user's confirmed note. Meta accepts these inside the 24-hour
  customer-service window (and to test recipients on test numbers).
- **Template message** (`WHATSAPP_USE_TEMPLATE=true`): sends the
  approved `policylens_policy_report` template with a document header
  (uploaded media id) + report-label body parameter — usable outside
  the window once Meta approves the template. Approval status: **not
  created** (no Meta app in this environment); see provider setup doc.

## Delivery statuses

`pending_confirmation → uploading_media → sending →
accepted_by_provider → sent → delivered → read` (last three from
verified webhooks only, monotonic — late events never regress a
status). Terminal: `failed` (reason + stage: `media_upload:` /
`message_submission:` prefix in `failure_detail`), `cancelled`
(reserved). Acceptance is never presented as delivery.

## Configuration status

No Meta credentials exist in this environment: sends record `failed /
provider_not_configured`. Preview/confirm/history/webhook-handshake
logic is fully functional and tested with mocked transports. See
`step-13-whatsapp-provider-setup.md` to enable.
