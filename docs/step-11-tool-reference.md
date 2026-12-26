# Step 11 — MCP Tool Reference

All tools return the standard envelope (§8):

- success: `{"success": true, "tool_name": …, "data": {…}, "message": …}`
- error: `{"success": false, "tool_name": …, "error_code": …, "message": …, "retryable": …}`

Identity is never an argument — it comes from the validated Bearer
token. Errors never contain stack traces, SQL, paths or secrets.

Common error codes: `resource_not_found` (missing **or** foreign id —
existence is never leaked), `invalid_argument`, `analysis_not_found`,
`analysis_not_ready`, `report_not_ready`, `database_unavailable`
(retryable), `authentication_required`, `delivery_not_configured`.

## 1. `get_policy_summary(document_id)`

Returns document name, latest analysis id, per-stage statuses
(analysis/extraction/ml/hybrid), the saved overview JSON (insurer,
policy name/type/number, sum insured, premium, period, waiting/
co-payment summaries), `missing_overview_fields` (explicit nulls), and
finding counts (pros/cons/questions). Works before any analysis runs
(statuses report `not_started`).

## 2. `get_policy_findings(document_id, category?)`

Saved presentation findings grouped as `pros`, `cons`,
`waiting_periods`, `exclusions`, `conditions`, `questions`; each item:
title, explanation, importance, related_condition, priority,
validation_status, category, page_number, clause_reference,
section_name, verbatim excerpt. `category` filters by group name or by
finding category (e.g. `exclusion`, `co_payment`); unknown categories
with no matches return `invalid_argument`. Includes
`open_conflicts` count.

## 3. `get_policy_evidence(document_id, clause_id? | finding_id?)`

Exactly one of `clause_id` / `finding_id` (else `invalid_argument`).
Returns verbatim original text, page number, clause reference, section
name, evidence status, and related findings (same excerpt). By finding:
status from the saved validation; by clause: status of referencing
findings, or `extracted (no saved finding)`.

## 4. `get_questions_to_ask(document_id)`

Policy-specific questions from the saved analysis with `reason`
(explanation), `priority`, and supporting excerpt/page references.

## 5. `get_policy_report(report_id)`

Report metadata: document/analysis ids, type, version, status,
language, error_message, file_size_bytes, `is_stale` (newer analysis
exists), timestamps, and `download_reference` — the relative
authenticated REST path `/api/v1/reports/{id}/download`, present only
when ready. Storage paths are never exposed.

## 6. `generate_policy_report(document_id, analysis_id?, report_type="full", force_new_version=false)`

Starts Step 10 generation in the background and returns immediately
with `status: "pending"`. Dedupe: an existing pending/generating/ready
report for the same analysis+type is returned with
`reused_existing: true` instead of regenerating; set
`force_new_version: true` for a new version. Poll
`get_policy_report` for the real status. Unfinished analyses return
`analysis_not_ready`/`no_analysis` (409-mapped) — nothing fabricated.

## 7. `send_policy_report_email(report_id, recipient_email, subject?, message?)`

**Step 11 contract only — sends nothing.** Validates the address and
report ownership/readiness, then returns `delivery_not_configured`
(`retryable: false`): *"Delivery is not configured yet (arrives in
Step 12/13). Nothing was sent…"* Real sending (Step 12) will require
explicit user confirmation.

## 8. `send_policy_report_whatsapp(report_id, recipient_phone, message?)`

Same contract guarantee as email, for Step 13. Validates phone shape
and ownership; never sends in Step 11.
