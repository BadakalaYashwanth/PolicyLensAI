# Step 15 — API test report

All route groups were exercised through the ASGI test client (pytest) and,
for the live flows, against the running servers. Summary by area; details in
`tests/test_step15.py` (22 tests) plus the per-step suites (139 baseline
tests still passing; final suite **161 passed**).

## Authentication & authorization

| Check | Result |
|---|---|
| No token on any protected route group (documents, analyses, reports, assistant, email, WhatsApp, agent) | 401 ✅ |
| Garbage / forged-secret / expired / ghost-user JWT | 401 ✅ |
| Upload without token | 401 before file handling ✅ |
| Cross-user GET/POST/DELETE on every object type (incl. report download bytes, conversation messages, delivery records, preview-by-report-id) | 404, no data leakage, owner objects intact ✅ |
| Auth rate limit (30 req/min/IP on POST /auth/*) | in place (middleware); behaviour unchanged |

## Input validation & error handling

| Check | Result |
|---|---|
| SQLi strings in login email/password, document search, language param | 422/401/200-empty as appropriate — never authenticated, never 500 ✅ |
| Wrong JSON types (numeric email, boolean password), non-UUID ids, oversized assistant message (>1000 chars) | 422 (or safe 404 for unknown ids) ✅ |
| Unknown language codes on every localized endpoint | 422 ✅ |
| Duplicate upload (same SHA-256, same owner) | 409 ✅ |
| Duplicate analyse / double confirm / reused confirmation token | safe 4xx or idempotent replay; exactly one delivery + one provider call ✅ |
| Expired confirmation (confirm and send) | 409 `confirmation_expired` ✅ |

## Upload & processing endpoints

Signature/MIME/extension/empty/size validation (413 over 10 MB); traversal
filenames stored safely; corrupted, password-encrypted and blank PDFs reach
terminal processing states with typed errors and no fabricated findings;
processing-status polling never 5xxs. (Details: §4 of the test plan.)

## Assistant / agent endpoints

Grounding statuses verified across answerable, unanswerable, multi-clause,
exception, ambiguous, unrelated, Telugu and injection questions (see
`docs/ai-evaluation-report.md`). Cross-document retrieval impossible
(own-document scoping tested semantically: another user's 20% co-payment
never surfaces). Agent (LangGraph) runs: missing-graph failures end as
`failed` with an error message — never silent success; email intent through
the agent creates at most an unconfirmed preview, provider untouched.

## Reports / deliveries / webhooks

Report generation from saved analysis only (downloaded PDF contains the
saved findings verbatim — checked by text extraction); owner-only download;
all 10 languages render ready (see performance report). Email/WhatsApp:
preview→confirm→send enforced, TTL + single-use confirmations, recipient
and report-ownership validation, rate-limited sends, idempotency keys.
Webhooks: Svix signature + timestamp tolerance, Meta HMAC + verify token,
replay-safe (duplicate events are no-ops). Provider-not-configured remains
an honest recorded failure — nothing is simulated as sent.

## Not covered in Step 15 (honest gaps)

- Live provider calls (Resend/Meta) — no credentials; mocked transports and
  `provider_not_configured` honesty asserted instead.
- LLM-backed explainer/rephrase/MT paths — no credentials.
- PostgreSQL wire behaviour — SQLite exercised; migrations are portable and
  were cycle-verified per step. Supabase Postgres validation belongs to
  Step 16.
