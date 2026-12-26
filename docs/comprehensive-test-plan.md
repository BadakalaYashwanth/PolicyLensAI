# Step 15 — Comprehensive test plan

Created before any Step 15 changes, per the step requirements. This plan
covers a testing / debugging / security / reliability review of the existing
PolicyLens AI implementation (Steps 1–14). **No rebuild.** Defects are fixed
in place with regression tests; unrelated architecture changes are out of scope.

## 1. System inventory (audit starting point)

| Area | Implementation | Primary risk |
|---|---|---|
| Frontend | Next.js 14 App Router, React drops, TS | XSS via document text, token in localStorage, responsive overflow |
| API | FastAPI, Pydantic schemas, JWT (HS256, PBKDF2-600k) | IDOR, auth bypass, validation gaps |
| DB | PostgreSQL-targeted; SQLite dev; Alembic migrations | Migration drift, injection (ORM mitigates) |
| Upload/processing | PyMuPDF, `validate_pdf_upload` (signature/MIME/size), OCR fallback | Malformed/encrypted/oversized PDFs, memory exhaustion |
| ML | TF-IDF logreg artifact v1.0.0, datasets in `backend/ml/` | Stale metrics, weak classes |
| Hybrid engine | 17 deterministic rules + TF-IDF retrieval + template/LLM explainer | Unsupported facts, wrong page refs, conflicts missed |
| Assistant | Deterministic composer + guarded LLM, subject-grounding guard | Prompt injection, cross-doc retrieval, invented answers |
| Reports | ReportLab (en) / WeasyPrint (non-en) from saved `ReportData` | Missing sections (fonts/shaping), stale-content drift |
| LangGraph | Checkpointed graph in `backend/app/agent/` | Failed node marked success, duplicate runs |
| MCP | Streamable HTTP :8001, JWT contextvar auth, enveloped tools | Auth bypass, ownership checks, ungated sends |
| Email | Resend; preview→confirm→send, Svix webhooks, idempotency keys | Ungated send, replay, expired confirmations |
| WhatsApp | Meta Cloud API; preview→confirm→send, HMAC webhooks | Same as email |
| i18n | `translation_service`, migration `c9d0e1f2a3b4` | Number drift, silent English fallback |
| Deployment | Supabase/Vercel accounts exist (no PolicyLens project yet) | CORS/header mismatches across origins, secret defaults |

## 2. Test areas and methods

1. **Frontend (Playwright, system install)** — every major screen/flow at
   375 / 390 / 768 / 1366 / 1920 px: auth, upload (valid/invalid files +
   error messages), processing status, analysis, evidence, assistant,
   report download, email/WhatsApp previews, language switching, keyboard
   navigation. Automated checks: horizontal overflow
   (`scrollWidth ≤ innerWidth`), console errors, broken images, focus
   reachability. Screenshots recorded under `screenshots/step15-*`.
2. **Backend API (pytest + httpx)** — all route groups: correct methods,
   401 without/with bad tokens, 403/404 cross-user IDOR sweep over
   documents, analyses, reports, conversations, deliveries, ML/extraction
   endpoints; validation (bad enums, oversized strings, malformed JSON);
   duplicate requests (re-upload same hash → 409; double analyse; double
   confirm-send → idempotent); rate limits (auth middleware 30/min/IP,
   assistant, email/WhatsApp send).
3. **PDF upload/processing** — valid digital, scanned (image-only), empty,
   corrupted, password-protected, multi-page, large (>10 MB → 413), tables,
   images, unicode-heavy, non-PDF renamed `.pdf`, PDF-signature text file.
   Assert: signature/MIME/size validation, graceful typed failures (no
   500s, no stack leaks), correct status transitions, page refs.
4. **Hybrid analysis evaluation** — controlled fictional policies with
   known ground truth (coverage, exclusions, waiting periods, co-payment,
   deductible, room rent, sub-limits, claim conditions, missing info,
   conflicting clauses). Metrics: per-category precision/recall/F1;
   evidence-correctness (every finding has evidence; page + document match);
   unsupported-fact rate; missing-info honesty; conflict surfacing.
5. **RAG/assistant evaluation** — answerable, unanswerable, multi-clause,
   exception, numeric, ambiguous, unrelated, non-English (te/hi),
   prompt-injection (user-side and document-side) scenarios. Assert
   grounding status, evidence relevance/page, no cross-user retrieval, no
   invented approvals/amounts.
6. **ML models** — load `insurance-clause-classifier_v1.0.0.pkl`, verify
   metadata/version, re-score the labelled TEST split in
   `backend/ml/datasets/test.jsonl` (macro-F1, per-class precision/recall,
   entity F1 where labels exist), confusion summary, inference on unseen
   synthetic clauses. Compare with Step 5 recorded values; do not retrain
   unless a defect is demonstrated.
7. **LangGraph** — node routing, checkpoint persistence/recovery, failure
   handling (a failing node must end the run as failed, never silently
   "completed"), duplicate-run protection, user isolation; existing
   `test_step9.py` plus injected-failure tests.
8. **PDF reports** — generate full/executive reports from ≥2 fictional
   policies in English + representative Indic languages (incl. all-10
   render smoke). Assert section presence, evidence/page refs via text
   extraction, no clipped/missing glyphs (text-extraction sanity), content
   equals saved analysis (no LLM re-generation at render time).
9. **MCP/email/WhatsApp security** — MCP auth (no/bad token → error
   envelope), tool ownership, recipient validation, confirmation required
   + TTL expiry + single-use, duplicate-send prevention, idempotency keys,
   webhook signature verification (bad signature, stale Svix timestamp,
   replayed event), provider-not-configured honesty. **No real sends.**
10. **Security audit** — code greps + behavioural probes: SQLi strings in
    auth/search params, XSS payload policy through UI, CSRF posture
    (bearer-token API, no cookies → note), CORS policy (incl. preflight for
    PATCH/Idempotency-Key), secrets scan (code + `.env*` inventory, values
    never printed), dependency audit (`pip-audit`, `npm audit`), plaintext
    logging review, path traversal via filenames, SSRF surface review
    (LLM/provider URLs from env only).
11. **Performance** — measured on this sandbox against live servers:
    health/login latency, upload+analyse end-to-end (small + multi-page),
    PDF extraction time, assistant latency distribution, report generation
    (en + te), dashboard load, small concurrency probe (8 parallel
    logins/assistant calls), API RSS during processing. Report actuals
    with environment caveats; no scalability claims beyond evidence.
12. **Regression** — full pytest suite after every fix; the 16-step manual
    workflow (register → upload → analyse → pros/cons/questions →
    assistant → evidence → report → download → email/WhatsApp previews →
    language switch → multilingual report) in browser.

## 3. Defect workflow

Each defect gets: ID, severity (Critical/High/Medium/Low), root cause, fix,
regression test in `backend/tests/test_step15.py` (or the owning suite),
and re-verification. Critical/High fixed before deployment readiness is
assessed. Tests are never weakened or deleted to pass.

## 4. Entry / exit criteria

- Entry: Steps 1–14 complete; baseline suite 139 passed (Step 14).
- Exit: all planned suites executed; Criticals/Highs fixed with regression
  tests; full suite green; 8 required Step 15 docs written; final report
  distinguishes verified / implemented-not-fully-tested / failed /
  blocked-by-credentials / not-implemented. **Stop before Step 16.**

## 5. Constraints

Synthetic documents only; no real emails/WhatsApp messages; no credential
values in any artifact; sandbox resources (stop dev servers before heavy
pytest runs — known OOM risk).
