# Step 13 — WhatsApp Provider Setup (Meta WhatsApp Cloud API)

**Provider selected: Meta WhatsApp Business Platform — Cloud API**
(official, direct integration). Requested template name:
`policylens_policy_report`.

## Status in this environment

❌ **Not configured.** No Meta credentials exist here (no
`WHATSAPP_ACCESS_TOKEN`, phone-number ID, app secret, or webhook
verify token in env). Per spec, nothing is simulated: preview/
confirm work fully; sending records `failed / provider_not_configured`
and the UI says exactly that.

## Why Meta direct (vs a BSP)

| Criterion | Meta Cloud API (chosen) | BSP (Twilio, 360dialog, …) |
|---|---|---|
| Media upload + document msg | ✅ native | ✅ via BSP abstraction |
| Templates / 24h window | ✅ native concepts | ✅ wrapped |
| Webhooks (sent/delivered/read) | ✅ signed HMAC | ✅ (BSP-specific signing) |
| Cost | Meta conversation pricing only | Meta + BSP markup/fees |
| Ops burden | Own Meta app + number | BSP onboarding faster |
| Fit here | Single business number, direct control | Unjustified middleman |

## Account setup (one-time, in Meta Business Manager)

1. Create a **Meta app** (Business type) at developers.facebook.com;
   add the **WhatsApp** product.
2. Create/select a **WhatsApp Business Account (WABA)**; verify the
   business (Business Settings → Business info; may require legal
   documents — Meta review can take days).
3. Register a **sender phone number**: use the free test number first
   (up to 5 test recipients), then a real number (a number can belong
   to only one WABA; it cannot be on WhatsApp already unless migrated).
   Note the **Phone Number ID** (not the number itself).
4. **Access token**: for testing, the temporary token from the app
   dashboard (expires ~24h). For production, create a **system user**
   with `whatsapp_business_messaging` + `whatsapp_business_management`
   permissions and generate a long-lived token.
5. **App secret** (App Settings → Basic) — used only to verify webhook
   signatures server-side.
6. **Test recipients**: add up to 5 phone numbers in WhatsApp → API
   Setup when using the test number.
7. **Template approval**: create template `policylens_policy_report`
   (DOCUMENT header sample required; category UTILITY, language
   `en_US`):

   ```
   Header: DOCUMENT (sample PDF required for approval)
   Body:
   Hello,

   Your PolicyLens AI insurance analysis report is ready.

   Report: {{1}}

   Please find your report attached.

   The report includes:
   - Policy overview.
   - Pros and Cons.
   - Important exclusions.
   - Waiting periods.
   - Policy restrictions.
   - Questions to Ask.

   Regards,
   PolicyLens AI
   ```

   {{1}} = report label (e.g. "Full report v1"). Adapted from the
   spec example: no recipient-name parameter is collected by the app,
   and Meta discourages personal data in template parameters.
   **Approval status: not created** (no Meta app exists here). Until
   approved, sends use document messages, which Meta only accepts
   inside the 24-hour customer-service window or to test recipients;
   outside-window delivery requires the approved template
   (`WHATSAPP_USE_TEMPLATE=true` after approval).

## Environment variables (server-side only, never committed)

| Variable | Required for | Notes |
|---|---|---|
| `WHATSAPP_ACCESS_TOKEN` | sending | System-user token in production |
| `WHATSAPP_PHONE_NUMBER_ID` | sending | Sender number's ID (digits) |
| `WHATSAPP_BUSINESS_ACCOUNT_ID` | reference | WABA id (media/templates admin) |
| `WHATSAPP_APP_SECRET` | webhooks | HMAC verification (`X-Hub-Signature-256`) |
| `WHATSAPP_WEBHOOK_VERIFY_TOKEN` | webhook handshake | Any long random string you choose; must match Meta's setting |
| `WHATSAPP_API_VERSION` | sending | Graph API version, default `v21.0` |
| `WHATSAPP_TEMPLATE_NAME` | template mode | Default `policylens_policy_report` |
| `WHATSAPP_TEMPLATE_LANGUAGE` | template mode | Default `en_US` |
| `WHATSAPP_USE_TEMPLATE` | sending mode | `true` = approved-template sends; `false` = document messages (default) |
| `WHATSAPP_MAX_MEDIA_MB` | validation | Default `100` (Meta document limit) |
| `WHATSAPP_CONFIRMATION_TTL_MINUTES` | confirmations | Default `10` |

## Webhook setup (Meta side)

WhatsApp → Configuration → Webhook callback URL:
`https://<your-host>/api/v1/whatsapp/webhook`, verify token = the
`WHATSAPP_WEBHOOK_VERIFY_TOKEN` value; subscribe to `messages`.
Events drive `sent → delivered → read / failed` (see
`step-13-webhook-setup.md`).

## Pricing / limits (summary, verify at enablement time)

Conversation-based pricing varies by country/category (utility
template conversations are the typical case here); the test number
tier is free. Media: documents up to 100 MB. Business-initiated
template messages are rate-limited per number tier.

## Honest behaviour while unconfigured

Preview/confirm/history function; send fails with
`provider_not_configured`, records a failed delivery + reason, and
the UI shows "WhatsApp delivery is not configured on the server yet.
Nothing was sent." No message IDs are invented, ever.
