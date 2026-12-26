# Step 11 — MCP Authentication

## Approach: reuse the application's JWTs

MCP clients authenticate with the **same Bearer JWT** the PolicyLens
REST API issues from `POST /api/v1/auth/register|login`
(`app.core.security.create_access_token`, HS256, `sub` = user id,
default 60-minute expiry).

The MCP SDK's built-in auth (`token_verifier` / OAuth provider) targets
OAuth 2.1 resource-server flows; PolicyLens already has a working
token system, so validation happens in the surrounding HTTP layer
(per spec §4), implemented by `McpSecurityMiddleware`:

1. Read `Authorization: Bearer <token>` (missing → 401 envelope).
2. `decode_access_token` (the app's own decoder) → user id or reject.
3. Load the `User` row (deleted/unknown users are rejected).
4. Store `AuthContext(user_id)` in a contextvar for the request;
   tools derive identity from it via `require_user_id()`.

Middleware is pure ASGI (no task-hopping), so the contextvar reliably
reaches tool handlers. Tokens are never logged; audit logs record
only user id, tool name, outcome code and latency.

## Ownership authorization

- No tool accepts a user id. Document/analysis/report access goes
  through the existing owner-scoped services
  (`get_owned_document`, `get_owned_analysis`, `get_owned_report`).
- Foreign or missing ids uniformly produce `resource_not_found` —
  cross-user probing cannot distinguish "exists" from "doesn't".
- Tool-level scope: the LangGraph adapter exposes only read +
  report-generation tools; delivery and destructive tools are not
  registered there at all.

## Client usage

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"you@example.com","password":"…"}' | jq -r .access_token)

# Streamable HTTP endpoint
curl -X POST http://127.0.0.1:8001/mcp \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{…}}'
```

## stdio local development

With `MCP_TRANSPORT=stdio`, identity comes from server configuration
(`MCP_LOCAL_USER_ID`), representing a trusted local boundary. In this
mode clients cannot choose a user; unset means tools refuse to run
(`authentication_required`). **Never** set `MCP_LOCAL_USER_ID` in
deployed HTTP mode.

## Configuration

| Variable | Meaning |
|---|---|
| `JWT_SECRET` | Shared with REST API (from `app.core.config`) — must match |
| `MCP_RATE_LIMIT_PER_MINUTE` | Per-user request budget (default 120) |
| `MCP_MAX_BODY_BYTES` | Request-size cap (default 1 MiB) |
| `MCP_LOCAL_USER_ID` | stdio-only local identity (default unset) |

No development credentials are hardcoded; the dev fallback secret in
`app.core.config` exists only for local sandbox runs and must be
changed for deployment (same requirement as the REST API).
