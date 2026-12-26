# Step 13 — WhatsApp API

Base path `/api/v1/whatsapp`. All endpoints except the webhook
require a Bearer JWT and are owner-scoped (foreign ids → 404, no
leakage). Errors use the standard `{detail, code}` envelope.

## Endpoints

| Method & path | Purpose |
|---|---|
| `POST /preview` (201) | Body `{report_id, recipient_phone, message?, retry_of_delivery_id?}`. Normalizes/validates the international number, checks ownership + readiness + attachment (size/type). Creates delivery (`pending_confirmation`) + confirmation token. Returns `{delivery_id, confirmation_token, expires_at, preview{…}}`. The plaintext token is returned **once**; only its SHA-256 hash is stored. |
| `POST /confirm` | Body `{confirmation_token}`. Marks the preview explicitly confirmed (idempotent until consumed). This is the user-confirmation action — UI only in practice. |
| `POST /send` | Body `{confirmation_token, recipient_phone?, message?}` + optional `Idempotency-Key` header. Atomically consumes the token, uploads media, submits the Meta message, returns the delivery (`accepted_by_provider` or error). Rate-limited (10/min/user → 429 `rate_limited`). Replay with same idempotency key returns the original delivery without re-sending. |
| `GET /deliveries?report_id=` | Owner's delivery history (newest first). |
| `GET /deliveries/{id}` | One delivery (owner only). |
| `GET /webhook` | Meta subscription handshake (`hub.mode`, `hub.verify_token`, `hub.challenge`). 200 + challenge on match; 403 otherwise; 503 when unconfigured. |
| `POST /webhook` | Signed Meta status events (no JWT). Verifies `X-Hub-Signature-256`, dedupes by `(wamid, status, timestamp)`, applies monotonic status updates. 401 on bad signature, 503 when the app secret is unset. |

## Phone numbers

Accepted: `+919876543210`, `0091 98765 43210`, separators
(spaces/dashes/parens), or bare international digits ≥11 chars.
Rejected (422): missing/short country code, leading zero, letters,
>15 digits. Stored/sent to Meta as digits only (country code, no
`+`); returned to the owner as `+<digits>`. Full numbers are never
written to server logs (masked form only).

## Error codes

`confirmation_required` (409) · `confirmation_expired` (409) ·
`confirmation_already_used` (409) · `report_not_ready` (409) ·
`invalid_report_file` (409) · `attachment_too_large` (422) ·
`validation_error` (422) · `provider_not_configured` (503) ·
`provider_timeout` / `provider_unavailable` / `provider_rate_limited`
(503) · `provider_auth_failed` / `provider_rejected` (502) ·
`rate_limited` (429) · `not_found` (404). For provider failures,
`failure_detail` prefixes the failing stage (`media_upload: …` or
`message_submission: …`) so upload vs send failures are separable.

## Delivery object

`{id, user_id, report_id, recipient_phone, message, provider,
provider_message_id, provider_media_id, template_name, status,
failure_reason, failure_detail, retry_count, retry_of_id, created_at,
submitted_at, delivered_at, read_at, updated_at}`.
