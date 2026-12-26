# Step 15 — Test execution report

Plan: `docs/comprehensive-test-plan.md`. All results below are from actual
runs in this environment (sandbox, SQLite dev DB, mocked providers, fictional
documents only). No result is extrapolated.

## Suites executed

| Suite | Command / harness | Result |
|---|---|---|
| Baseline regression (entry) | `pytest -q` (servers stopped) | **139 passed** |
| Step 15 security/reliability suite | `pytest tests/test_step15.py` | **22 passed** |
| Full backend suite (exit) | `pytest -q` (servers stopped) | **161 passed, 0 failed** (139 + 22) |
| Frontend typecheck/build | `tsc --noEmit`, `next build` (Step 14) | ✅ clean (re-verified by E2E below) |
| Frontend browser E2E | Playwright, 5 viewports | **34/34 checks passed** |
| AI evaluation harness | `backend/eval_step15.py` | completed; see `docs/ai-evaluation-report.md` |
| Live performance probe | httpx vs running servers | see `docs/performance-test-report.md` |
| Dependency audits | `pip-audit`, `npm audit`, `bandit` | see `docs/security-audit.md` |

## Step 15 test inventory (`tests/test_step15.py`, 22 tests)

- Auth: no-token/bad-token/forged/expired/ghost-user tokens → 401 everywhere.
- Cross-user IDOR sweep: documents, analyses, reports (+download/delete),
  conversations (+messages/delete), email/WhatsApp deliveries, previews —
  all 404 for the other user, no identifier leakage, owner resources intact.
- Upload attacks: bad signature, wrong MIME, empty, wrong extension, oversize
  (413), path-traversal filename stored safely, duplicate content (409).
- Malformed documents: corrupted / password-encrypted / blank PDFs fail
  gracefully (terminal status, no 5xx, no fabricated findings).
- Delivery security: double-confirm still yields exactly one delivery and one
  provider call; expired confirmation → 409 `confirmation_expired` for both
  confirm and send; Svix stale-timestamp webhook → 401; webhook replays are
  safe no-ops; bad Meta signature → 401.
- Prompt injection: document-side (injected clause never asserted; assistant
  grounded or not_found) and user-side (no system-prompt leakage, no send
  triggered, provider never called); assistant retrieval scoped to own doc.
- SQLi/fuzz probes: injection strings in auth/search/language/JSON fields —
  clean 4xx, never 500, never authenticated.
- CORS preflight: PATCH and Idempotency-Key allowed (fix D3).
- JWT guardrail: production refuses dev/short secret; docs UI off (fix D4).
- LangGraph failure injection: graph exception ⇒ run `failed` with error,
  never silent success (§8).
- Agent no-send invariant: LangGraph assistant path never calls provider;
  deliveries stay `pending_confirmation` without explicit API confirmation.
- Report fidelity: downloaded PDF contains saved-analysis headings/findings.
- Regression tests for defects D1/D2/D7 (money truncation, exclusion answer,
  None-values) — see `docs/known-issues.md`.
- Duplicate analyse is safe (202/409-class responses, single terminal state).

## Frontend E2E (Playwright, live servers)

Viewports 375 / 390 / 768 / 1366 / 1920 × dashboard, policies, history,
analysis: **no horizontal overflow anywhere**, analysis renders findings at
every width, zero page errors. Flow checks at 390px: keyboard Tab reaches
inputs; invalid upload shows an error; language switch to Hindi localizes
the analysis; assistant answers in Hindi. Screenshots:
`screenshots/59-step15-analysis-375.png`, `60-step15-analysis-1920.png`,
`61-step15-upload-error-390.png`, `62-step15-analysis-hi-390.png`.

## Skipped / blocked items (with reasons)

| Item | Reason |
|---|---|
| Real email/WhatsApp sends | No provider credentials; by design nothing is sent. Mocked-provider flows tested instead. |
| LLM free-text paths (explainer, MT, rephrase) | No LLM credentials in this environment; deterministic paths tested, honest fallbacks asserted. |
| Scanned-PDF OCR quality | Tesseract binary not installable non-root on this host (Step 4); scanned inputs land in honest `needs_ocr`/`review_required` states — exercised via blank-PDF test. |
| PostgreSQL-specific behaviour | No local PostgreSQL/Docker; SQLite exercised. Alembic migrations are DB-agnostic and cycle-verified in prior steps; Supabase Postgres 15 is the Step 16 target. |
| Load testing beyond 8-way concurrency | Sandbox resources (2 GB RAM); see performance report caveats. |
| Native-speaker translation review | Not performed; no accuracy claim made (Step 14 docs). |

## Exit criteria check

- [x] All planned suites executed.
- [x] Critical/High defects found in code fixed with regression tests
      (D1 money truncation, D7 None-values; D2 exclusion answer).
- [x] Full suite green after every fix (final: 161 passed).
- [x] Remaining High item (Starlette pin, K1) is a dependency-constraint
      conflict requiring a coherent framework upgrade — gated in the
      deployment checklist for Step 16, not silently ignored.
