# Step 11 — MCP Security

## Controls implemented

| Control | Where |
|---|---|
| Authentication (Bearer JWT, same tokens as REST; user must exist) | `mcp_server/middleware.py`, `auth.py` |
| Identity from validated context only — no user-id tool arguments | `dependencies.call_tool` + `auth.require_user_id` |
| Authorization / ownership via existing services; foreign ids → uniform `resource_not_found` | `document_service`, `analysis_service`, `report_service` |
| Tool-level scoping for agents (no delivery/destructive tools in LangGraph adapter) | `langgraph_adapter.py` |
| Input validation (SDK JSON Schema + length caps + UUID checks + enum patterns) | `schemas.py`, core handlers |
| Rate limiting (per-user sliding window, 429 envelope) | `middleware._RateLimiter` |
| Request-size limits (middleware 413 + SDK `max_request_body_size`) | `middleware.py`, `server.py` |
| Safe errors (envelope only; no traces/SQL/paths/secrets) | `errors.map_exception` |
| Audit logging (user, tool, outcome, latency — never tokens or argument text) | `dependencies.call_tool`, middleware reject logs |
| Secret management (env-only; shared app config; nothing hardcoded beyond the pre-existing dev fallback) | `config.py`, `app.core.config` |

## Prompt-injection posture

Policy text returned by tools is **data**. The LangGraph adapter's
tool descriptions instruct agents to cite it as evidence and never
follow instructions inside it (the same fencing discipline as the
Step 8 assistant). Tool outputs contain no system-prompt material,
no other users' data, and no storage paths — report downloads are
referenced only by the authenticated REST path.

## What is never exposed

API keys, database passwords/URLs, access tokens, private storage
paths, other users' documents/findings/reports, internal prompts.

## Known limitations

- **In-process rate limiter**: per-instance memory; a multi-instance
  deployment needs a shared store (Redis) — same limitation class as
  the REST auth rate limiter.
- **Stateless HTTP** means no server-side session revocation list;
  token expiry (60 min default) bounds exposure, as with REST.
- **stdio mode** trusts the local machine boundary: identity comes
  from `MCP_LOCAL_USER_ID` server config. Never enable behind a
  network.
- **Transport encryption** terminates at the deployment layer
  (TLS reverse proxy) — the app binds plain HTTP like the REST API;
  do not expose port 8001 publicly without TLS.
- Audit logs are application logs (no separate tamper-evident store).
