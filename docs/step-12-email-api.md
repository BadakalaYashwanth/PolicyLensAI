# Step 12 — Email API

Base path `/api/v1/email`. All endpoints except the webhook require a
Bearer JWT and are owner-scoped (foreign ids → 404, no leakage).
Errors use the standard `{detail, code}` envelope.

## Endpoints

| Method & path | Purpose |
|---|---|
| `POST /preview` (201) | Body `{report_id, recipient_email, subject?, message?, retry_of_delivery_id?}`. Validates ownership, readiness, recipient, attachment (size/type). Creates delivery (`pending_confirmation`) + confirmation token. Returns `{delivery_id, confirmation_token, expires_at, preview{…attachment info}}`. The plaintext token is returned **once**; only its SHA-256 hash is stored. |
| `POST /confirm` | Body `{confirmation_token}`. Marks the preview explicitly confirmed (idempotent until consumed). This is the user-confirmation action — UI only in practice. |
| `POST /send` | Body `{confirmation_token, recipient_email?, subject?}` + optional `Idempotency-Key` header. Atomically consumes the token, submits to Resend, returns the delivery (`accepted_by_provider` or error). Rate-limited (10/min/user → 429 `rate_limited`). Replay with same idempotency key returns the original delivery without re-sending. |
| `GET /deliveries?report_id=` | Owner's delivery history (newest first). |
| `GET /deliveries/{id}` | One delivery (owner only). |
| `POST /webhooks/resend` | Svix-signed provider events (no JWT). Verifies signature + timestamp tolerance (5 min), dedupes by event id, updates status (`delivered`/`bounced`/`failed`). 401 on bad signature, 503 when the webhook secret is unset. |

## Error codes

`confirmation_required` (409) · `confirmation_expired` (409) ·
`confirmation_already_used` (409) · `report_not_ready` (409) ·
`invalid_report_file` (409) · `attachment_too_large` (422) ·
`validation_error` (422) · `provider_not_configured` (503) ·
`provider_timeout` / `provider_unavailable` / `provider_rate_limited`
(503) · `provider_auth_failed` / `provider_rejected` (502) ·
`rate_limited` (429) · `not_found` (404).

## Delivery object

`{id, user_id, report_id, recipient_email, subject, message, provider,
provider_message_id, status, failure_reason, failure_detail,
retry_count, retry_of_id, created_at, submitted_at, delivered_at,
updated_at}` — delivery rows are created at preview and follow the
full lifecycle (see `step-12-email-architecture.md`).
