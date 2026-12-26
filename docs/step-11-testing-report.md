# Step 11 — Testing Report

## Automated tests (`backend/tests/test_step11.py`, 13 tests)

All 15 spec scenarios covered:

| # | Scenario | Test |
|---|---|---|
| 1 | Policy summary retrieval | `test_policy_summary_and_findings_via_client` (in-memory MCP client) |
| 2 | Findings retrieval | same (groups, category filter, evidence fields) |
| 3 | Evidence retrieval | `test_evidence_by_finding_and_clause` (verbatim text + page equality) |
| 4 | Questions retrieval | `test_questions_to_ask` (reason/priority/evidence) |
| 5 | Report metadata | `test_report_tools_roundtrip_and_dedupe` |
| 6 | Report generation | same (pending → ready, download reference only when ready) |
| 7 | Unauthorized document access | `test_cross_user_access_blocked_everywhere` |
| 8 | Unauthorized report access | same (get/generate/delivery all blocked) |
| 9 | Invalid arguments | `test_invalid_arguments_and_missing_document` (bad UUID, both/neither evidence ids, unknown category) |
| 10 | Missing documents | same (random UUID → `resource_not_found`) |
| 11 | Database unavailable | `test_database_unavailable_envelope` (monkeypatched session → retryable envelope, no internals) |
| 12 | Report generation failure | `test_report_generation_failure_status` (renderer forced to raise → status `failed`) |
| 13 | Unconfigured delivery tools | `test_unconfigured_delivery_tools` (both tools → `delivery_not_configured`, "Nothing was sent") |
| 14 | Authentication failure | `test_authentication_required_without_context` + `test_http_security_middleware` (401 no/bad token over real HTTP, plus 429/413) |
| 15 | Cross-user attempts | `test_cross_user_access_blocked_everywhere` (incl. no `SampleCare` leakage in envelopes) |

Integration: `test_tools_discoverable_via_mcp_client` (8 tools +
schemas via official SDK client session), envelope shape asserted
throughout, `failure` paths never raise out of tools, and
`test_langgraph_adapter_scoped_tools` (adapter excludes delivery
tools; other user's adapter is denied).

**Result: 13/13 passed. Full backend suite: 103 passed** (90 prior +
13 new), exit code 0.

## Live verification (§11)

- MCP server started on port 8001 (Streamable HTTP) against the dev
  database; REST backend on 8000 unchanged.
- Official MCP Inspector (`npx @modelcontextprotocol/inspector`,
  v0.15.0) was started successfully (proxy 6277, UI 6274; served
  HTTP 200 — verified with curl) **but its React UI did not render
  under the sandbox Chromium** within extended timeouts (navigation
  committed; app content never appeared). Per spec §11
  ("or another compatible MCP client"), verification was completed
  with the **official SDK client over real HTTP**
  (`screenshots/run_step11_mcp_client.py`):
  register → upload fixture → analyse → connect (Bearer JWT) →
  `list_tools` (8 tools with schemas) → summary, findings (all +
  waiting-period filter), evidence by finding, questions,
  generate report → poll to `ready` → both delivery contracts
  (`delivery_not_configured`, nothing sent) → cross-user denial
  (`resource_not_found`, no data leakage). **ALL CHECKS PASSED.**
- Evidence: `screenshots/step11-mcp-client-log.txt` and screenshot
  `screenshots/44-mcp-client-calls.png`.

## Notes / defects found during testing

- `finding_counts` initially keyed by `pros/cons/questions` vs stored
  kinds `pro/con/question` (returned zeros) — fixed with an explicit
  kind map; covered by the summary test.
- Cores initially raised on error paths when called directly
  (LangGraph/tests); fixed with the `@enveloped` decorator so every
  entry point returns the standard envelope.
- SDK 2.x incompatibility (renamed FastMCP, Starlette 1.x vs FastAPI
  pin) resolved by pinning `mcp==1.30.0`; web stack unchanged and
  regression-checked (full suite green).
