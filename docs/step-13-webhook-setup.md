# Step 13 — WhatsApp Webhook Setup

## Endpoints

- **Verification (GET)** `GET /api/v1/whatsapp/webhook?hub.mode=subscribe&hub.verify_token=…&hub.challenge=…`
  — echoes the challenge (200) iff `hub.verify_token` matches
  `WHATSAPP_WEBHOOK_VERIFY_TOKEN` (constant-time compare); 403 on
  mismatch; 503 while the verify token is unset.
- **Events (POST)** `POST /api/v1/whatsapp/webhook` — Meta
  `messages` field webhooks. Every request must carry
  `X-Hub-Signature-256: sha256=<hex>` = HMAC-SHA256 of the raw body
  keyed with `WHATSAPP_APP_SECRET`; bad/missing signatures → 401 and
  no state is touched. Unset app secret → 503.

## Meta-side configuration

1. Deploy the backend at a public HTTPS URL.
2. Meta app → WhatsApp → Configuration → **Webhook callback URL**:
   `https://<host>/api/v1/whatsapp/webhook`.
3. **Verify token**: the same random string as server-side
   `WHATSAPP_WEBHOOK_VERIFY_TOKEN`; click *Verify and save* (drives
   the GET handshake above).
4. **Subscribe** to the `messages` object field (status updates for
   sent/delivered/read/failed).

## Event processing

Meta status payloads carry `entry[].changes[].value.statuses[]`
(`id` = wamid, `status`, `timestamp` unix seconds, `recipient_id`).
Meta provides **no unique event id** for statuses, so dedupe keys on
the composite `"{wamid}:{status}:{timestamp}"` (unique column);
re-delivered identical events return `duplicate:true` and change
nothing.

Status application is **monotonic** by rank
(`accepted_by_provider < sent < delivered < read`): out-of-order or
repeated older events never regress a delivery. `failed` events set
`failed / provider_failed_event` (unless already `read`). Timestamps
from the event set `delivered_at` / `read_at`. Unknown wamids are
stored as events with no delivery (auditable, harmless).

Inbound `messages[]` payloads are accepted (200) and ignored — this
service sends only; it does not implement a chat inbox.

## Testing locally

With `WHATSAPP_APP_SECRET` set, sign a payload exactly as Meta does:

```python
sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
# POST body with header X-Hub-Signature-256: sig
```

`tests/test_step13.py::test_webhook_lifecycle` exercises the GET
handshake (valid + invalid token), valid/invalid signatures,
sent→delivered→read progression, duplicate suppression, out-of-order
protection, forged-signature rejection, and failed events.
