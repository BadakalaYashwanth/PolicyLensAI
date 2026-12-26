# MCP WhatsApp Integration Plan — PolicyLens AI

> MCP tool `send_policy_report_whatsapp`. **MCP invokes the authorized WhatsApp provider; it does not itself deliver messages.** Not implemented in Step 1. No credentials configured.

## 1. Proposed MCP tool

**Tool**: `send_policy_report_whatsapp`
**Inputs**:
- `recipient_number: str` (E.164 with country code, validated)
- `report_id: UUID`
- `message: str`
- `delivery_format: enum` (link | pdf | summary_text)

**Output**: `{ delivery_id, status, provider, message_id, timestamp }`

## 2. Provider evaluation

| Provider | Notes |
|----------|-------|
| **WhatsApp Business Platform — Cloud API** (Meta) | Official, webhook events, template messaging for outbound-initiated convos. **Recommended.** |
| Approved BSPs (Twilio, 360dialog, MessageBird) | Wrapper over Cloud API; easier onboarding, extra cost. |

**Recommendation**: Use **Meta WhatsApp Cloud API** directly (or a BSP if onboarding speed preferred). Decision deferred to Step 13 (requires business account + approval).

## 3. Workflow (per brief)
1. User selects **WhatsApp** on results screen.
2. User confirms the recipient number (E.164).
3. App prepares the message (respecting template rules).
4. User **previews** content.
5. User **explicitly confirms** sending.
6. Backend **verifies authorization** (report ownership; recipient consent recorded).
7. MCP invokes the authorized provider.
8. App records delivery status in `whatsapp_delivery_records`.

## 4. Compliance & safety requirements
- **Recipient consent**: must have opt-in before messaging; record consent timestamp.
- **Template requirements**: outbound-first messages often require pre-approved templates; cache/register templates.
- **Webhook events**: verify signature; update delivery status from `sent`/`delivered`/`read`/`failed`.
- **Unauthorized sharing prevention**: never send a report the user does not own; reject mismatched `report_id`.
- **Secure links**: prefer **expiring, scoped report links** (signed URL, short TTL) instead of attaching the full PDF publicly; do **not** expose private documents through public URLs.

## 5. API & cost considerations
- Meta Cloud API: per-24h conversational pricing; template vs free-form tiers.
- Webhook infra needed (public endpoint + signature verification).
- Idempotency key per `(report_id, recipient, attempt)` to avoid duplicate sends.

## 6. Error handling
- Invalid/non-E.164 number → reject pre-call.
- Missing consent → block with clear message.
- Provider 4xx (template/permission) → actionable error; 5xx → retry w/ backoff.
- Always record terminal status; surface retry in UI.

## 7. MCP server design (target)
- Register `send_policy_report_whatsapp` in `backend/app/mcp/server.py`.
- Tool registry + execution logging; AuthZ in FastAPI before MCP call.
- Webhook receiver route (`/api/v1/delivery/whatsapp/webhook`) verifies Meta signatures.

## 8. Approval required (Step 13)
- Create/link Meta Business account; supply token + phone ID; register templates; accept cost & consent obligations.
