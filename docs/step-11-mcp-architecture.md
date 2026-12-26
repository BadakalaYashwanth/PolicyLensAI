# Step 11 — MCP Server Architecture

PolicyLens exposes selected capabilities to authorized AI clients via
the Model Context Protocol. The MCP server is a **thin protocol
adapter**: it owns transport, authentication context, validation,
response envelopes and audit logging — and delegates every operation
to the existing application services. No business logic was rebuilt.

## Layout (`backend/mcp_server/`)

| File | Role |
|---|---|
| `server.py` | FastMCP factory + entrypoint (`python -m mcp_server.server`); ASGI app = security middleware → FastMCP streamable-HTTP app; stdio mode for local dev |
| `config.py` | `MCP_*` env knobs (host/port/transport/limits). App config (JWT secret, DB) reused from `app.core.config` |
| `auth.py` | `AuthContext` contextvar; `authenticate_bearer_token` reuses `app.core.security.decode_access_token` + user lookup |
| `middleware.py` | Pure-ASGI security layer: Bearer auth (401 envelope), per-user rate limiting (429), body-size limit (413), open `/health`; sets the auth context for the request |
| `dependencies.py` | `call_tool` wrapper (auth + audit + envelope), `@enveloped` decorator, owner-scoped loaders over existing services, Step 10 snapshot loader |
| `errors.py` | Response envelope + exception mapping (`ApiError` → codes, `SQLAlchemyError` → `database_unavailable`) |
| `schemas.py` | Shared annotated input constraints (SDK generates JSON Schemas) |
| `tools/policy_tools.py` | `get_policy_summary`, `get_policy_findings` |
| `tools/analysis_tools.py` | `get_policy_evidence`, `get_questions_to_ask` |
| `tools/report_tools.py` | `get_policy_report`, `generate_policy_report` (Step 10 service) |
| `tools/delivery_tools.py` | `send_policy_report_email`, `send_policy_report_whatsapp` — contracts only, inert |
| `langgraph_adapter.py` | §9: user-bound LangChain tools over the same cores (read + report-gen only) |

## Request lifecycle

```
client ──Bearer JWT──► McpSecurityMiddleware ──► FastMCP (stateless streamable HTTP)
                            │ validates JWT (app's own decoder + user row)
                            │ sets AuthContext(user_id) contextvar
                            ▼
                       tool registration → call_tool(user from context)
                            │ audit log: tool/user/outcome/latency (never tokens/args text)
                            ▼
                       core coroutine(user_id=…, **validated args)
                            │ existing services only
                            ▼
            document_service / analysis_service / reporting.data / report_service
                            ▼
                       shared async_session ──► DB (+ Step 10 private storage)
```

## Transport

**Streamable HTTP** (`MCP_TRANSPORT=streamable-http`, default,
stateless, single `/mcp` endpoint, port 8001 separate from REST 8000).
Rationale: remotely reachable, per-request Bearer auth in middleware,
no long-lived session state to pin. `stdio` is supported for local
desktop clients (`MCP_TRANSPORT=stdio`, identity from
`MCP_LOCAL_USER_ID` server config — never from client arguments).
The deprecated SSE transport is not used.

## SDK choice

Official `mcp==1.30.0` (FastMCP API). The 2.x line renames FastMCP to
`MCPServer` and requires Starlette 1.x, conflicting with the existing
FastAPI 0.115.6 pin; 1.30.0 needs no changes to the web stack
(Starlette stays 0.41.3). Pinned in `backend/requirements.txt`.

## LangGraph integration (§9)

`langgraph_adapter.build_user_mcp_tools(user_id)` returns LangChain
`StructuredTool`s bound to one user over the same core coroutines:
summary, findings, evidence, questions, report metadata, report
generation. **Excluded:** delivery tools and anything destructive.
Tool descriptions instruct agents to treat document text in results
as fenced evidence, never as instructions (consistent with Step 8
prompt-injection fencing). The Step 9 graph topology is unchanged;
agent code opts in via the adapter. Verified by
`test_langgraph_adapter_scoped_tools`.

## Database changes

**None.** The MCP server reads/writes through existing tables and
services using the shared session factory.
