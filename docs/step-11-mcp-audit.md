# Step 11 — MCP Audit

## 1. Existing MCP implementation

**None.** No `mcp` package was installed before this step, no MCP
server/client code exists, and no tool registry is referenced anywhere
in `backend/app/`. The word "MCP" appears only in planning docs
(Steps 1–2) and in the now-removed 501 stubs' future notes.

Installed during Step 11 (backend `.venv`):

- `mcp==1.30.0` — official Model Context Protocol Python SDK
  (FastMCP API). The 2.x line was rejected: it renamed FastMCP to
  `MCPServer` and pulls Starlette 1.x, which conflicts with the
  existing FastAPI 0.115.6 pin (Starlette <0.42). 1.30.0 works with
  the current stack unchanged (Starlette 0.41.3).
- `langchain-core 1.9.6` / `langgraph 1.3.6` were already present
  (Step 9) — used for the §9 adapter, no new packages needed there.

## 2. Current backend architecture (verified)

- **FastAPI 0.115.6** app (`app/main.py`), routers mounted under
  `/api/v1` (`app/api/router.py`): auth, documents, analyses, jobs,
  presentation, assistant, agent (Step 9 LangGraph), reports (Step 10).
- **Auth:** HS256 JWT Bearer tokens issued by `/auth/*`;
  `app.core.security.decode_access_token(token) -> user_id | None`;
  `app.api.deps.get_current_user` resolves the `User` row. Ownership
  is enforced in services (`get_owned_document` etc. return 404-style
  `ApiError` for foreign ids — existence is never leaked).
- **DB:** SQLAlchemy 2 async; `app.database.session.async_session`
  is the shared session factory (SQLite dev/tests with WAL +
  busy_timeout, PostgreSQL in production via `DATABASE_URL`).
  Config is centralised in `app.core.config.get_settings()`
  (pydantic-settings, env-driven) — the MCP server reuses it instead
  of duplicating configuration.
- **Analysis data:** `analyses.overview` JSON (Step 4),
  `analysis_findings` presentation rows (Step 7: kind pro/con/question,
  category, `extra{priority, related_condition, validation_status}`),
  `extracted_clauses/sections/fields` (Step 4), `analysis_conflicts`
  (Step 6). Step 10's `reporting.data.prepare_report_data` already
  snapshots all of this read-only.
- **Reports (Step 10):** `report_service.create_report /
  schedule_generation / get_owned_report / list_reports /
  delete_report`; private flat storage via `storage_service`;
  authenticated download at `GET /reports/{id}/download`.
- **LangGraph (Step 9):** `app/services/agent/` package
  (state/nodes/graphs/runner) orchestrates existing services;
  the assistant (`app/services/assistant.py`) is already refactored
  into composable prepare/compose seams.
- **Logging:** stdlib logging with `policylens.*` loggers; API errors
  use the `{detail, code}` envelope (`app.core.exceptions`).

## 3. Services MCP can expose (reuse map)

| MCP need | Existing entry point reused |
|---|---|
| Policy summary | `document_service.get_owned_document` + `analysis_service.get_latest_analysis` + `overview` JSON (same read as Step 7 overview route) |
| Findings / pros / cons / questions | `reporting.data.prepare_report_data` snapshot (Step 10 data layer) — no new queries duplicated beyond what it already does |
| Evidence | `extracted_clauses` + `analysis_findings.supporting_excerpt` joins already implemented in `reporting/data.py` section lookup |
| Report metadata | `report_service.get_owned_report` |
| Report generation | `report_service.create_report` + `schedule_generation` (Step 10 background renderer) |
| Download reference | relative REST path `/api/v1/reports/{id}/download` (never a storage path) |

## 4. Missing functionality (this step builds only these)

1. MCP server package (`backend/mcp_server/`) + streamable-HTTP entrypoint.
2. Auth middleware mapping Bearer JWT → authenticated user context
   (the SDK's built-in auth is OAuth-oriented; our app JWTs are
   validated in the surrounding HTTP layer, per spec §4).
3. Tool layer with the standard response envelope, input validation,
   ownership checks, audit logging, rate limiting, body-size limits.
4. Delivery tool **contracts** only — registered, validated,
   ownership-checked, always returning `delivery_not_configured`.
5. LangGraph adapter exposing read-only + report tools to the agent
   with per-user scoping (delivery/destructive tools excluded).
6. Tests (`tests/test_step11.py`) + a client verification script.

## 5. Proposed architecture

```
MCP client ──Bearer JWT──► ASGI middleware (auth, rate-limit, size-limit, audit)
                              │ sets AuthContext(user_id) contextvar
                              ▼
                         FastMCP (streamable HTTP, stateless)
                              │ tools thin-wrap core coroutines
                              ▼
                         mcp_server/tools/*.py  (validate → ownership → envelope)
                              │
                              ▼
              existing services (document/analysis/report/reporting.data)
                              │
                              ▼
              async_session (shared config) ──► DB + private storage
```

Core tool logic lives in plain async functions taking an explicit
`user_id`; the MCP transport and the LangGraph adapter both call the
same functions, so ownership rules exist in exactly one place.

## 6. Transport recommendation

**Streamable HTTP** (SDK 1.30 `transport="streamable-http"`,
`stateless_http=True`): single endpoint, request/response friendly,
works behind the existing deployment story, and supports per-request
Bearer auth in middleware. stdio is supported for local/desktop
clients via `MCP_TRANSPORT=stdio` but is not the deployed default.
The deprecated SSE transport is not used.

## 7. Security requirements (implemented in §3–§4 of the build)

- Identity derives only from a validated JWT in the HTTP layer —
  never from tool arguments (no `user_id` parameter exists on any tool).
- Owner-scoped reads/writes through existing services; foreign ids
  uniformly error as `resource_not_found` (no existence leakage).
- Structured error envelope; no stack traces, SQL, paths or secrets.
- Audit log per call: user id, tool, outcome code, latency — never
  tokens, arguments' free text, or document content.
- Rate limit per authenticated user; max request body size;
  tool inputs treated as untrusted (pydantic validation, length caps).
- Retrieved policy text is fenced as data in LangGraph adapters and
  never executed as instructions (consistent with Step 8 hardening).
- Delivery tools: registered but inert in Step 11; when implemented
  (Steps 12–13) they will require explicit confirmation.
