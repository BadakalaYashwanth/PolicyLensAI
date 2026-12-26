# Step 13 — WhatsApp Security & Privacy

## Threat-oriented controls

| Threat | Control |
|---|---|
| LLM/agent sends without user intent | Send requires a token only the authenticated REST `confirm` action can activate; MCP tools cannot confirm, LangGraph adapter has preview-only WhatsApp tool (`confirmation_required` otherwise). |
| Confirmation replay / double-send | Atomic single-use consumption (`UPDATE … WHERE consumed_at IS NULL`) + optional `Idempotency-Key` replay returning the original delivery. Verified (provider called exactly once per stage). |
| Token theft / reuse across reports or recipients | 256-bit random tokens, SHA-256-hashed at rest, 10-min expiry, bound to user+report+recipient+message snapshots; mismatches rejected. Plaintext exists only in the preview response. |
| Cross-user report access | All flows owner-scoped; foreign report/token/delivery → 404 (`resource_not_found` in MCP). Tested end-to-end (REST + MCP + token presentation by another user, envelope contains no recipient leak). |
| Recipient manipulation (swap number after confirm) | Confirmed-snapshot binding on normalized digits; differing number → `invalid_argument` (MCP) / 422 (REST). Tested. |
| Wrong/corrupt/oversized attachment | Exact stored PDF bytes; Meta document size cap (configurable, default 100 MB) + `%PDF-` magic enforced at preview and send. |
| Unsolicited/spam messaging | Every send needs a fresh explicit confirmation for that exact report+number; the 24-hour window + approved-template rules are surfaced in the UI note; no marketing/broadcast capability exists. A single confirmed report send grants no ongoing consent (by design — no "remember this number"). |
| Provider credential leakage | Access token/app secret in env only, server-side; never in responses/logs. Meta error bodies reduced to safe codes client-side (detail truncated, server logs only). |
| Webhook forgery / replay | `X-Hub-Signature-256` HMAC-SHA256 verification + GET verify-token handshake; events deduped by composite id; forged signature → 401 with zero state change (tested). |
| Phone-number exposure | Numbers normalized to digits; full numbers never logged (masked `+91***10` form in audit logs); visible only to the owning user in their own delivery history. |
| Spam/abuse loop | Per-user send rate limit (REST 10/min; MCP middleware limit also applies); confirmation expiry bounds queued previews. |
| Confusing acceptance with delivery | Statuses + UI copy strictly separate `accepted_by_provider`/`sent` from webhook-confirmed `delivered`/`read`. |

## Audit logging

Logs: preview created (masked number), send accepted/failed (stage +
reason code), webhook processed (type + delivery id). Never: access
tokens, app secret, full phone numbers, confirmation tokens, message
bodies, report content.

## Privacy / policy notes

- Recipient numbers are stored on the owner's own delivery records
  (needed for history/retry) and visible only to that user.
- The PDF goes only to the number the owner confirmed, as a media
  upload — no public/permanent links are generated.
- No unofficial WhatsApp Web automation/browser scripting anywhere;
  only the official Meta Cloud API.
- Processing follows WhatsApp Business Platform policy constraints
  (opt-in via the user's explicit send action; utility messaging
  only; template approval required outside the 24h window).

## Residual limitations

- Provider not configured in this environment (see provider setup
  doc): live deliverability, template approval, and number quality
  ratings can only be verified with a real Meta app + number.
- Rate limiter is in-process (single instance), consistent with the
  existing REST/MCP limiters.
- Inbound messages are not handled (send-only integration).
