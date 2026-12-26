# Step 15 — Deployment readiness checklist

Assessment date: end of Step 15. **Verdict: code is functionally verified
(161 backend tests, 34/34 browser checks, AI evaluation) but NOT yet cleared
for public deployment** — two dependency gates (K1, K2) and the Step 16
platform work below must complete first. Nothing in this step was deployed.

## Connected platform inventory (read-only check, Step 15)

- **Supabase**: account reachable; existing projects `visualization`
  (ap-southeast-2) and `NeoWallet` (ap-south-1), both INACTIVE, Postgres 15.
  No PolicyLens project exists yet — Step 16 should create a dedicated
  project (or restore one deliberately) rather than reuse unrelated ones.
- **Vercel**: account reachable; existing projects are unrelated
  (portfolio/auth/etc.). No PolicyLens project exists yet — Step 16 creates
  one.

## Blocking gates (must pass before public launch)

- [ ] **K1 — Starlette/MCP/FastAPI coherent upgrade.** `starlette 0.41.3`
      (multiple advisories) is pinned by `mcp==1.30.0` + `fastapi==0.115.6`.
      Upgrade the trio together; re-run `test_step11.py` (incl. live MCP
      subprocess + SDK client) and the full suite; re-run pip-audit.
- [ ] **K2 — Next.js upgrade.** 14.2.21 carries a critical dev-server
      advisory + high build-chain advisories (postcss/glob). Upgrade to a
      fixed Next major (audit suggests 16.x), re-run `tsc`, `next build`,
      and the Playwright viewport suite.
- [ ] **Secrets in platform env (never in repo)**: `JWT_SECRET` (≥32 chars,
      identical on API + MCP — D4 guardrail enforces in production),
      `DATABASE_URL` (Supabase pooling URL), `RESEND_API_KEY` + verified
      `EMAIL_FROM`, Meta WhatsApp token/phone-id/app-secret/webhook verify
      token, optional `LLM_*` if MT/explainer is enabled.
- [ ] `ENVIRONMENT=production` set on API + MCP (enables secret guardrail
      and disables OpenAPI docs UI).
- [ ] CORS origins set to the real frontend origin(s) (D3 fix ensures
      PATCH + Idempotency-Key preflights pass cross-origin).
- [ ] Frontend deployed with `NEXT_PUBLIC_API_BASE_URL` pointing at the
      real API origin (not the dev rewrite).

## Platform work (Step 16 scope, inventoried here)

- [ ] Supabase project: run Alembic migrations against Postgres
      (`c9d0e1f2a3b4` head), verify downgrade/upgrade cycle on a scratch
      branch, enable row-level expectations (app enforces ownership in code;
      DB policies optional defence-in-depth).
- [ ] API + MCP hosting: backend is a long-lived uvicorn app (job threads,
      WeasyPrint, ML models) — needs a VM/container host, **not** serverless
      functions. Frontend (Next.js) fits Vercel.
- [ ] Persistent storage for uploads/reports (currently local disk under
      `STORAGE_ROOT`) — object storage + signed, owner-only access.
- [ ] Webhook endpoints publicly reachable with the configured secrets;
      Resend/Meta dashboard configuration; test sends only with owner
      approval.
- [ ] Tesseract on the API host if OCR for scanned policies is required
      (K7); otherwise accept `needs_ocr` review flow.
- [ ] Custom domain + TLS; rate limiting at the edge in addition to the
      in-app limiters (auth/IP, assistant, sends, MCP 120/min).
- [ ] Backups/monitoring/logging retention; error alerting on job failures.

## Verified ready (evidence in Step 15 reports)

- [x] Full regression suite green (161 tests) incl. security suite (22).
- [x] Cross-user isolation, auth, upload validation, webhook signatures,
      confirmation TTL/single-use, agent-no-send invariant — all tested.
- [x] AI quality measured (ML multilabel micro-F1 0.8739; entity F1 0.8738
      post-fix; hybrid eval 0 fabricated numbers post-fix; assistant
      grounding incl. injection resistance).
- [x] All 10 languages render reports; frontend verified at 5 viewports.
- [x] No committed secrets; honest provider-not-configured behaviour.

## Explicit non-goals / accepted residuals at launch candidate

- Pillow CVE (no upstream fix) — monitor (K3).
- Indic PDF copy/paste extraction imperfect on some conjuncts (K4).
- Partial i18n coverage + no native-speaker review (K6) — UI must keep the
  MT/fallback labelling.
- localStorage JWT tradeoff (K5) — revisit if threat model changes.
