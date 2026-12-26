# Step 12 — Email Security & Privacy

## Threat-oriented controls

| Threat | Control |
|---|---|
| LLM/agent sends without user intent | Send requires a token that only the authenticated REST `confirm` action can activate; MCP/LangGraph tools cannot confirm (`confirmation_required`). Agent adapter has preview-only email tool. |
| Confirmation replay / double-send | Atomic single-use consumption (`UPDATE ... WHERE consumed_at IS NULL`) + optional `Idempotency-Key` replay returning the original delivery. Verified in tests (provider called exactly once). |
| Token theft / reuse across reports or recipients | Tokens are 256-bit random, stored SHA-256-hashed, 10-min expiry, bound to user+report+recipient+subject snapshots; mismatches rejected. Plaintext exists only in the preview response. |
| Cross-user report access | All flows go through owner-scoped services; foreign report/token/delivery → 404 (`resource_not_found` in MCP). Tested end-to-end (REST + MCP + token presentation by another user). |
| Recipient manipulation (swap recipient after confirm) | Confirmed snapshot binding; differing recipient/subject → `invalid_argument`. Tested. |
| Wrong/corrupt attachment | Bytes read from the exact stored report; size cap (default 10 MB) and `%PDF-` magic enforced at preview and send. |
| Provider credential leakage | Key in env only (`RESEND_API_KEY`), server-side; never in responses/logs/docs. Provider error bodies are reduced to safe codes + short names in server logs. |
| Webhook forgery / replay | Svix HMAC-SHA256 signature verification with 5-minute timestamp tolerance; events deduped by unique provider event id. Invalid signatures → 401 (tested). |
| Spam/abuse loop | Per-user send rate limit (REST 10/min; MCP middleware limit also applies); confirmation expiry bounds queued previews. |
| Confusing acceptance with delivery | Statuses and UI copy strictly separate `accepted_by_provider` from webhook-confirmed `delivered`. |

## Audit logging

Logs: preview created, send accepted/failed (user, delivery, reason
code), webhook processed (event type, delivery id). Never: tokens,
API keys, recipient lists in bulk, email bodies, report content.

## Privacy notes

- Recipient addresses are stored on the owner's own delivery records
  (required for history/retry) and visible only to that user.
- The PDF is sent only to the recipient the owner confirmed; no
  public/permanent links are generated (attachment delivery only).
- User-supplied message text is HTML-escaped in the HTML template.
- No report content is sent to any third party besides the chosen
  email provider and the user-confirmed recipient.

## Residual limitations

- Provider is not configured in this environment (see provider setup
  doc) — live deliverability (SPF/DKIM alignment, domain reputation)
  can only be verified once credentials + a verified domain exist.
- Rate limiter is in-process (single instance), consistent with the
  existing REST/MCP limiters.
- Confirmation tokens live 10 minutes; there is no "remember this
  recipient" concept (by design — every send is freshly confirmed).
