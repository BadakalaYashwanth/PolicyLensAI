# MCP Email Integration Plan — PolicyLens AI

> MCP tool `send_policy_report_email`. **MCP invokes a REAL authorized provider; MCP itself does not send email.** Not implemented in Step 1. No credentials configured.

## 1. Proposed MCP tool

**Tool**: `send_policy_report_email`
**Inputs**:
- `recipient_email: str` (validated RFC 5322)
- `report_id: UUID`
- `subject: str`
- `message: str` (optional)
- `attachment_preference: enum` (attach_pdf | link_only)

**Output**: `{ delivery_id, status, provider, timestamp }`

## 2. Provider evaluation

| Provider | Pros | Cons | Best for |
|----------|------|------|----------|
| **Gmail API** (OAuth2) | Free tier, familiar, scoped OAuth | Per-user OAuth consent, quota | User-linked Gmail accounts |
| **Microsoft Graph** (Entra ID) | Enterprise, scoped perms | Azure setup overhead | Enterprise/Outlook users |
| **Resend** (API key) | Simple API, high deliverability, transactional | Paid, domain auth (DKIM) needed | App-owned sender domain |

**Recommendation**: Support **Resend** as the primary app-owned sender (simple, reliable, attachment-friendly) with **Gmail API / Microsoft Graph** as user-linked alternatives. Decision deferred to Step 12 (requires credentials + approval).

## 3. Workflow (per brief)
1. User selects **Email** on results screen.
2. User enters recipient.
3. App shows **preview** (subject + message + attachment note).
4. User **explicitly confirms** sending.
5. Backend **verifies report ownership** (recipient must be allowed; report belongs to user).
6. MCP invokes the authorized provider with a short-lived token.
7. Provider returns result (message id / status).
8. App records delivery status in `email_delivery_records`.

## 4. Authentication & permissions
- Provider credentials stored in secret manager (never in repo).
- OAuth flows require explicit user consent scopes (`mail.send` minimal).
- Backend mints scoped, short-lived provider tokens; MCP server receives them via secure channel, not long-lived secrets.

## 5. API & cost considerations
- Resend: per-email cost; attachment size limits (plan chunking if large).
- Gmail/Microsoft: rate limits; respect retry/backoff.
- Cache provider result; idempotency key per `(report_id, recipient, attempt)` to prevent duplicates.

## 6. Error handling
- Invalid recipient → reject before provider call.
- Provider 4xx (auth/quota) → surface actionable error; 5xx → retry w/ backoff.
- Failure → `status = failed`, logged with `delivery_id`; UI offers retry.
- Never silently succeed; always record terminal status.

## 7. MCP server design (target)
- `backend/app/mcp/server.py` registers `send_policy_report_email` via official Python MCP SDK.
- Tool registry + execution logging (who/when/which report).
- AuthZ enforced in FastAPI layer **before** MCP call (ownership check).

## 8. Approval required (Step 12)
- Choose provider(s); supply credentials; confirm consent UX; accept cost model.
