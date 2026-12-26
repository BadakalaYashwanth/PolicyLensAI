# Step 13 — MCP WhatsApp Tool

`send_policy_report_whatsapp` (Step 11 contract) is now the real,
confirmation-gated send path. It delegates to
`app.services.whatsapp_service.send_whatsapp` — the same core the
REST endpoint uses — so MCP and UI sends have identical guarantees.

## Inputs

| Param | Required | Notes |
|---|---|---|
| `report_id` | yes | Must match the confirmed preview's report |
| `recipient_phone` | yes | International format with country code (e.g. `+919876543210`); normalized server-side; must match the confirmed recipient |
| `confirmation_token` | yes (Step 13+) | Issued at preview; only valid after the user confirmed in the app |
| `confirmation_id` | no | Alias for `confirmation_token` (spec §6 naming) |
| `message` | no | If given, must match the confirmed message snapshot |

Identity comes from the MCP auth context (validated Bearer JWT) —
never from arguments.

## Behaviour matrix

| Situation | Envelope |
|---|---|
| No/blank token, or token not yet confirmed | `success:false, error_code:"confirmation_required"` — LLM cannot self-authorize |
| Token expired | `confirmation_expired` |
| Token already consumed | `confirmation_already_used` |
| Token belongs to another user / unknown | `resource_not_found` (no leakage) |
| Invalid/incomplete phone number | `invalid_argument` |
| Recipient differs from confirmed snapshot | `invalid_argument` |
| Report differs from confirmed preview | `invalid_argument` |
| Provider not configured | `provider_not_configured` (recorded failed delivery; nothing sent) |
| Media upload auth failure | `provider_auth_failed` (delivery detail names the `media_upload` stage) |
| Provider timeout/unavailable/rate-limited | corresponding `provider_*` code, `retryable:true` |
| Provider rejection (e.g. outside 24h window, unapproved template) | `provider_rejected` |
| Success | `success:true`, data = delivery record with `status:"accepted_by_provider"`, `provider_message_id` (wamid) and `provider_media_id`; message states acceptance ≠ delivery |

## LangGraph boundary (§10)

The agent adapter exposes `prepare_whatsapp_preview` (creates a
pending preview via the service) but **no** confirm and **no** send
tool. The agent may show the preview and ask the user to confirm in
the app; it must never invent a recipient number (only numbers the
user provided may be used) and never claim a message was sent.
Verified by `test_langgraph_adapter_prepares_but_cannot_send`
(Step 13) and the updated Step 11 gating test.
