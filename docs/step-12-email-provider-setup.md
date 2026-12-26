# Step 12 — Email Provider Setup

## Selected provider: Resend

| Criterion | Assessment |
|---|---|
| Developer accessibility | Sign-up + API key in minutes; generous free tier (100 emails/day) |
| API support | Official REST API (`POST https://api.resend.com/emails`); attachments as base64; idempotency keys supported |
| Cost | Free tier suitable for dev/test; paid tiers scale cheaply |
| Reliability | Modern deliverability-focused provider, good reputation tooling |
| Authentication | Single API key (`RESEND_API_KEY`) over HTTPS — no OAuth app registration |
| Integration complexity | One endpoint; webhooks use Svix signatures (verifiable with stdlib HMAC) |
| Production suitability | Verified-domain sending, suppression lists, delivery/bounce webhooks |

Alternatives considered: **Gmail API** (Google OAuth consent + workspace
/domain constraints — heavy for a multi-user app), **Microsoft Graph**
(Azure app registration + delegated permissions — heavy), **Amazon SES**
(AWS account, identity verification, production-access review —
viable but slowest to enable). Resend minimises setup while remaining
a real production provider. The integration calls the official REST
API via `httpx` (already a dependency) — no extra SDK required.

## Configuration status in this environment

**Not configured.** No `RESEND_API_KEY`, no verified sending domain.
Consequences (by design, honest behaviour):

- Preview/confirm/list/history all work.
- Send attempts fail with `provider_not_configured`; the delivery is
  recorded as `failed` with that reason. Nothing is simulated and no
  success is ever claimed without a provider response.
- Tests exercise request construction/response handling with a mocked
  HTTP transport and clearly-labelled test keys; they never send mail.

## To enable real sending

1. Create an account at resend.com; verify your sending domain
   (SPF/DKIM/DMARC DNS records provided by Resend).
2. Create an API key (sending scope) and set:
   - `RESEND_API_KEY=re_…`
   - `EMAIL_FROM=PolicyLens AI <reports@your-verified-domain>`
   - `EMAIL_PROVIDER=resend`
3. (Optional, for status webhooks) Create a webhook endpoint pointing
   to `POST /api/v1/email/webhooks/resend`, subscribe to
   `email.delivered`, `email.bounced`, `email.failed`, and set
   `RESEND_WEBHOOK_SECRET=whsec_…`.
4. Restart backend + MCP server. Send one test email from the UI and
   confirm `accepted_by_provider`, then watch the delivery flip to
   `delivered` via webhook.

## Environment variables (all optional; unset = unconfigured)

| Variable | Default | Purpose |
|---|---|---|
| `EMAIL_PROVIDER` | `resend` | Provider selector (`resend` supported; anything else → `provider_not_configured`) |
| `RESEND_API_KEY` | _(empty)_ | Resend API key (server-side secret) |
| `EMAIL_FROM` | `PolicyLens AI <onboarding@resend.dev>` | Sender (must be on a verified domain in production) |
| `RESEND_WEBHOOK_SECRET` | _(empty)_ | Svix signing secret for webhooks |
| `EMAIL_MAX_ATTACHMENT_MB` | `10` | Attachment size cap before provider submission |
| `EMAIL_CONFIRMATION_TTL_MINUTES` | `10` | Confirmation token lifetime |
| `EMAIL_SEND_TIMEOUT_SECONDS` | `20` | Provider HTTP timeout |

Never commit real keys; use the deployment secret manager.
