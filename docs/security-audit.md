# Step 15 — Security audit

Scope: FastAPI backend, Next.js frontend, MCP server, email/WhatsApp
integrations, upload/processing pipeline, configuration. Method: code audit
(greps + targeted reads), behavioural adversarial tests
(`tests/test_step15.py`), `pip-audit`, `npm audit`, `bandit`. No real
secrets were printed anywhere; `.env` inventory checked by key name only
(only `.env.example` files exist — no committed credentials).

## Fixed in Step 15

| ID | Sev | Finding | Fix |
|---|---|---|---|
| D3 | Medium | CORS preflight would reject `PATCH` (used by `/auth/me/language`) and the `Idempotency-Key` header cross-origin — production deployment blocker once frontend/API are on different origins. | `allow_methods` += PATCH/PUT; `allow_headers` += Idempotency-Key (`app/main.py`). Regression: `test_cors_preflight_patch_and_idempotency_header`. |
| D4 | Medium | JWT signing secret fell back to the well-known default `dev-only-change-me` with no guardrail; OpenAPI docs exposed in every environment. | `ENVIRONMENT=production` refuses the dev default and any secret < 32 chars at startup (Settings validator — covers API **and** MCP, which share settings); docs/redoc/openapi disabled in production; loud warning otherwise. Regression: `test_jwt_production_guardrail`. |
| D5 | Medium | Upload route read the entire file into memory before size validation (memory-DoS via huge upload despite the 10 MB limit). | Early `file.size` rejection + bounded read (`max+1` bytes); service-side signature/size checks unchanged. Covered by `test_upload_attacks` (413). |
| D6 | Medium | `python-multipart 0.0.20` and `PyJWT 2.10.1` had multiple published advisories (pip-audit). | Bumped to `python-multipart==0.0.31`, `PyJWT==2.15.0` in `requirements.txt`; auth smoke + full suite re-verified. |
| D1 | High | Money-entity regex truncated multi-digit amounts (`Rs.10,000` → `Rs.1`), so deductible/sub-limit explanations stated wrong values. (Correctness/security of displayed financial facts.) | `_MONEY_RE` fixed in `ml/inference/entities.py`. Regression tests + entity F1 improved 0.7446 → 0.8738. |
| D7 | High | Co-payment/room-rent/sub-limit rules emitted `of None` statements when a labelled clause lacked the value entity (phantom findings with fabricated-looking text). | Verbatim text fallbacks in `rules/common.py`; rules skip valueless results. Regression: `test_no_none_values_in_findings`. |
| D2 | Med-High | Assistant answered an explicitly excluded expense with the coverage headline ("states coverage…"). | `_clause_is_exclusion` guard in the coverage composer + translatable sentence. Regression: `test_excluded_expense_not_answered_as_covered`. |

## Verified secure (no action needed)

- **Authentication**: PBKDF2-HMAC-SHA256, 600k iterations, per-password salt,
  constant-time verify. JWT HS256 with pinned algorithm, `type=access`
  check, expiry enforced. Forged/expired/ghost-user tokens → 401
  (behaviourally tested). Per-IP rate limit on `/auth/*` (30/min) plus
  per-user limits on assistant and delivery sends.
- **Authorization/IDOR**: every object access is owner-scoped; cross-user
  sweep over documents, analyses, reports, conversations, deliveries,
  previews, deletes, downloads → 404 with no existence leakage
  (`test_cross_user_idor_sweep`).
- **SQL injection**: SQLAlchemy ORM everywhere; injection probes in auth,
  search, language and JSON fields → clean 4xx, no bypass.
- **XSS**: no `dangerouslySetInnerHTML` in the frontend; React escaping;
  document text (incl. a `<script>`-carrying policy clause exercised in
  Step 14/15 flows) renders as text. Token in `localStorage` is the standard
  SPA tradeoff — residual risk accepted and noted (K5).
- **File upload**: server-side extension + MIME + `%PDF-` signature +
  emptiness + size (413) validation; content-hash dedupe (409); storage
  keys are server-generated (traversal filenames cannot escape storage).
  Encrypted/corrupt PDFs fail processing gracefully (`pdf_encrypted` typed
  error), never 500.
- **Webhooks**: Resend Svix verification with timestamp tolerance (stale →
  401) and constant-time compare; Meta `X-Hub-Signature-256` +
  verify-token constant-time compares; replays are idempotent no-ops.
- **Delivery safety**: preview → confirm → send is mandatory on every path
  (REST, MCP, LangGraph); confirmations expire (10 min TTL), are single-use
  (atomic consume, 409 on reuse), sends are rate-limited and idempotency-key
  aware; the assistant/agent can only *prepare* previews (provider call
  count asserted 0 in tests).
- **CSRF**: stateless bearer-token API (no cookies/session auth) — classic
  CSRF surface does not apply; Authorization header required on all
  non-webhook endpoints.
- **SSRF/extraction**: outbound provider/LLM URLs come only from server env
  configuration, never from user input; PDF text extraction uses PyMuPDF on
  validated bytes (no shelling out to user-controlled commands; OCR via
  pytesseract is disabled-by-absence on this host and lands in honest
  review states).
- **Prompt injection**: document-side instructions are treated as evidence
  text only (deterministic composer + subject-grounding guard); user-side
  injection neither leaks instructions nor triggers sends (tested).
- **Secrets hygiene**: no `.env` with real values in the repo (examples
  only); model artifacts gitignored; error responses use typed
  `ApiError` codes without stack traces. FastAPI docs remain dev-only via
  the D4 guardrail.
- **Bandit**: no High/Medium issues. Lows reviewed: `assert` invariants in
  services (B101 — not security decisions; removal under `-O` would not open
  a path because surrounding checks raise typed errors), `xml.sax.escape`
  in the ReportLab renderer (B406 — we escape our own strings, never parse
  untrusted XML), try/except/continue in extractors (B112).

## Remaining dependency findings (see known-issues.md)

- **Starlette 0.41.3** (multiple advisories): pinned by
  `mcp==1.30.0` (`starlette>=0.40,<0.42`) together with
  `fastapi==0.115.6`. Fix requires a coherent fastapi+mcp+starlette upgrade
  with MCP regression — scheduled as a Step 16 deployment gate (K1).
- **Next.js 14.2.21**: critical advisory is dev-server origin verification
  (production `next start`/Vercel serving unaffected); postcss/glob/minimatch
  advisories are build-toolchain. Fix requires a Next major upgrade —
  Step 16 gate (K2).
- **Pillow 13.0.0** CVE-2026-137940: no fixed upstream version exists yet
  (13.0.0 is latest) — monitor (K3). **pytest 8.3.4**: test-only (K3).

## Verdict

No Critical or High *application-code* vulnerabilities remain open after
Step 15 fixes. Two dependency items (K1, K2) must be resolved or explicitly
accepted before public deployment — they are hard gates in
`docs/deployment-readiness-checklist.md`.
